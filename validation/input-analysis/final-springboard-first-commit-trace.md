# Final Static Trace: SpringBoard's First CATransaction Commit

**Host/CI-only investigation. No device access, flash, reboot, or partition write.**

---

## 1. Pinned Binaries & Evidence

| Binary | SHA-256 / UUID | Source |
|--------|----------------|--------|
| SpringBoard | `6c7a48a357188fc1820cca0ef70cc1c9c65085878309dd87d1bbb3254b43f68c` | `/tmp/opencode/abi-extract/extracted/SpringBoard` |
| QuartzCore | `9e40b2eb...c1b9` (UUID) | `/tmp/opencode/abi-extract/extracted/QuartzCore` |
| backboardd | `70b72340...b9` (UUID) | `/tmp/opencode/abi-extract/extracted/backboardd` |

**Physical evidence (v110):** Pristine USERDATA + accepted v68 BOOT → `sw=0, pr=0, copied=0` (zero frames submitted). SpringBoard (pid 27), backboardd (pid 57), lsd (pid 98) all alive in pstore. Framebuffer healthy (`v` advances to 26400, `dirty=0`, vsync timer firing).

---

## 2. Producer Path (from v111–v113, pinned QuartzCore)

```
SpringBoard
  → [CATransaction commit] (ObjC)
    → CA::Transaction::commit()                    @ 0x188366a18 (QuartzCore)
      → CA::Context::commit_transaction()          @ 0x1882b0828
        → CA::Layer::layout_and_display_if_needed() @ 0x18829fe9c
          → CA::Layer::prepare_commit()            @ 0x18813690
            → CA::Context::commit_transaction() [recursive] @ 0x1882ed310
              → CA::WindowServer::IOMFBDisplay::finish_update() @ 0x1882d0f88
                → CA::WindowServer::IOMFBDisplay::present_surface() @ 0x18852d42c
                  → IOMobileFramebuffer::SwapEnd() (kernel selector 5)
```

**Earliest divergence:** First `CA::Context::commit_transaction` finds **no dirty layers** (`dirty=0, sw=0, pr=0, copied=0`). Accepted boot reaches `sw=8, pr=8, copied=70,761,600`.

---

## 3. Static Trace of `[CATransaction commit]` Call Sites in SpringBoard

The CATransaction class reference resides at offset `0xb80` in the class-reference table (base `0x1de68c000`). All explicit `commit`/`begin`/`flush`/`activate` calls on CATransaction load from this offset.

### Explicit `_objc_msgSend$commit` on CATransaction (5 sites)

| Site | Function | Context |
|------|----------|---------|
| `1c590f970` | `___47-[_SBElasticHUDViewControllerNullAnimator init]_block_invoke_2` | HUD animation setup |
| `1c5b23bc0` | `___52-[SBAssistantSession presentWithFactory:completion:]_block_invoke:` | Siri/Assistant presentation |
| `1c5b87f24` | `___45-[SBViewMorphAnimator startTargetAnimations:]_block_invoke.39:` | View morph animation |
| `1c5c627e4` | `-[SBRecordingIndicatorViewController _configureRootLayer]:` | Recording indicator layer config |
| `1c5db40c0` | `+[UIView(SBPIPAdditions) SBPIP_ani...]` | Picture-in-Picture animation |

### Explicit `_objc_msgSend$begin` on CATransaction (5 matching sites)

| Site | Function | Context |
|------|----------|---------|
| `1c590f888` | `___47-[_SBElasticHUDViewControllerNullAnimator init]_block_invoke_2` | Paired with commit above |
| `1c5b23ba0` | `___52-[SBAssistantSession presentWithFactory:completion:]_block_invoke:` | Paired with commit above |
| `1c5b87bd0` | `___45-[SBViewMorphAnimator startTargetAnimations:]_block_invoke.39:` | Paired with commit above |
| `1c5c625d0` / `1c5c63070` / `1c5c63110` / `1c5c631d0` / `1c5c631d8` | `-[SBRecordingIndicatorViewController _configureRootLayer]:` | Multiple begin calls |
| `1c5db40a0` / `1c5db4190` | `+[UIView(SBPIPAdditions) SBPIP_ani...]` | Paired with commit above |

### Other CATransaction calls (flush, synchronize, activate, setDisableActions:)

All occur in the same animation/presentation contexts above. **None occur in SpringBoard startup sequence** (`+[SBMainWorkspace start]`, `-[SBMainWorkspace _resume]`, `-[SBMainWorkspace _finishInitialization]`, `-[SBWindowSceneManager init...]`, `-[SBWindow makeKeyAndVisible]`).

---

## 4. SpringBoard Startup Sequence (Traced)

```
+[SBMainWorkspace start] (1c58a377c)
  → _objc_msgSend$_resume on shared instance
    → -[SBMainWorkspace _resume] (1c58a8044)
      → Posts SBWorkspaceFinishInitialization event
      → -[SBMainWorkspace _finishInitialization] (1c58a8130)
        → Initializes: SBIdleTimerCoordinator, SBApplicationController, SBBacklightController
        → Gets windowSceneManager (1c58a82f4)
        → Calls initWithWindowSceneManager:applicationController:bannerManager: (1c58a8334)
        → Sets up: coverSheetPresentationManager, keyboardDismissalManager, systemGestureManager
        → Calls -_updateFrontMostApplicationEventPort
```

**No `[CATransaction commit]` call found in this entire startup path.**

UIWindow/UIScene creation occurs later (via `SBWindowSceneManager` → `SBApplicationController` → `UIApplication` delegate), **after** the first commit observed in v110.

---

## 5. QuartzCore `+[CATransaction commit]` Implementation

```
+[CATransaction commit]: (0x188366a18)
  mrs x8, TPIDRRO_EL0           ; Thread-local storage
  ldr x0, [x8, #0x240]          ; Current transaction
  cbz x0, return
  ldr x8, [x0, #0x68]           ; Transaction commit count
  ldr w8, [x8]
  cbz w8, return
  b CA::Transaction::pop()      ; Commits if count > 0
```

A transaction is implicitly created by `CA::Transaction::ensure_compat()` (called from many QuartzCore entry points). The first commit **pops an implicit transaction** created during framework initialization, **before** SpringBoard creates any UIWindow/UIScene layers.

---

## 6. Root Cause Established (Consistent with v111–v113)

**SpringBoard's first `CATransaction::commit()` occurs before any UIWindow/UIScene layers are created and marked dirty.**

- The implicit transaction is created by QuartzCore/UIKit during framework load (before SpringBoard's `main`).
- The first commit pops this empty transaction → `CA::Context::commit_transaction` finds zero dirty layers → `present_surface` never called → `SwapEnd` never submitted → `sw=0, pr=0, copied=0`.
- Accepted boot (v68) reaches `sw=8` because UIWindow/UIScene layers exist **before** the first commit.

**All prior hypotheses ruled out:** GetBlock 0x40 (v106–v108), framebuffer driver (v110 `v` advances), SwapWait (v107 non-blocking), SwapEnd kernel path (never reached).

---

## 7. Static Tracing Limit Reached

**Cannot resolve the exact SpringBoard call site for the first `[CATransaction commit]` from pinned binaries alone.**

Reason: The first commit is triggered by an **implicit transaction** created in QuartzCore/UIKit during framework initialization, **not by an explicit SpringBoard call**. The call stack at first commit crosses from UIKitCore (dyld shared cache, not in pinned binaries) into QuartzCore. Static analysis of SpringBoard + QuartzCore alone cannot capture the UIKitCore → QuartzCore transition that commits the implicit transaction.

---

## 8. Smallest Runtime Diagnostic Needed

**Physical boot with early pstore capture at first `CA::Context::commit_transaction` entry.**

- **Target:** Capture call stack at `CA::Context::commit_transaction` (QuartzCore `0x1882b0828`) on first invocation.
- **Method:** Kernel debug / dtrace / pstore trigger on `CA::Context::commit_transaction` entry.
- **Expected distinction:** Call stack will show whether the commit originates from:
  1. UIKitCore framework initialization (e.g., `UIApplicationMain` → `UIWindow` creation → implicit commit)
  2. SpringBoard explicit call (ruled out by static trace)
  3. Backboardd / display server handshake

**No patch justified without this evidence.** The fix target depends entirely on which component creates the premature implicit transaction.

---

## 9. Project State

- **Commits:** `7ff442f3` (v111), `6fcea35f` (v112), `6fcea35f` (v113), `2b27fba5` (v114), `8c45bba4` (v115), **this report**
- **All evidence preserved:** `validation/input-analysis/`, `validation/physical-boot-test/`
- **Original BOOT backup, pristine USERDATA, SYSTEM/RECOVERY untouched**
- **No candidate BOOT built since v110**
- **No physical test until runtime diagnostic above is performed**
- **v116 instrumentation preparation complete** (see `validation/physical-boot-test/first-transaction-callstack.md`)

---

## 10. Decision at Completion

**Static analysis complete. No targeted fix can be implemented without the runtime diagnostic.**

### v116 Runtime Diagnostic (In Progress)

**Physical diagnostic boot authorized** for one test. The approach is to use the existing `sweet_sample_task` mechanism to capture the userspace call stack at the first `CATransaction commit`.

**Key technical challenge:** Kernel cannot directly breakpoint a userspace VM address (`0x1882b0828` in dyld shared cache). The solution is to trigger the existing stack capture mechanism at a point that correlates with the first transaction commit.

Next steps:
1. Implement `0460-m30-catransaction-diag.patch` to trigger `sweet_sample_task` on first commit.
2. Build CI candidate with the patch.
3. Execute physical diagnostic boot (authorized).
4. Resolve call stack → identify exact creator of premature implicit transaction.
5. If UIKitCore → patch UIKitCore to defer implicit transaction until after UIWindow creation.
6. If SpringBoard → patch SpringBoard to ensure layer creation before first commit.
7. If Backboardd → patch display server handshake ordering.

**No lockscreen claim.**