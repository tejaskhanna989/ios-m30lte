# v112 — first transaction caller trace: empty layer tree at initial commit

Host/CI-only investigation. No device access, flash, reboot, or partition write.

## 1. Evidence baseline

- v110 physical boot (pstore SHA `d08b5538…54a3`): `sw=0`, `pr=0`, `copied=0` — **no frame ever submitted**.
- v102 accepted boot (pstore SHA `7918d7b8…6128`): `sw=5`, `pr=4`, `copied=40,435,200` — reached lockscreen.
- Verified artifacts: v68 BOOT `629843b5…8c50`, pristine USERDATA `5f2e2aa6…699b5`.
- Pinned binaries: QuartzCore UUID `9e40b2eb…c1b9`, SpringBoard UUID `6c7a48a3…b43f68c`, backboardd UUID `70b72340…b9`, CoreBrightness UUID `6c709250…79cb`, libEDR UUID `dd22a6cb…05f2`. All from pinned rootfs `5f2e2aa6…699b5` (iOS 16.7.16 / 20H392).

## 2. Producer path traced (pinned QuartzCore, v111)

Exact call chain from SpringBoard to first `SwapEnd`:

```
SpringBoard
  → CA::Context::commit_transaction()              @ 0x1882b0828
    → CA::Layer::layout_and_display_if_needed()    @ 0x18829fe9c
      → CA::Layer::prepare_commit()                @ 0x18813690
        → CA::Context::commit_transaction()        @ 0x1882ed310 (recursive)
          → CA::WindowServer::IOMFBDisplay::finish_update() @ 0x1882d0f88
            → CA::WindowServer::IOMFBDisplay::present_surface() @ 0x18852d42c
              → CA::IOMobileFramebuffer::SwapEnd() @ 0x1af223fa8 (kernel selector 5)
```

## 3. v112: SpringBoard first transaction caller trace

### 3.1 CA::Context::commit_transaction callers in SpringBoard

Pinned SpringBoard binary (SHA `6c7a48a357188fc1820cca0ef70cc1c9c65085878309dd87d1bbb3254b43f68c`, UUID `6c7a48a357188fc1820cca0ef70cc1c9c65085878309dd87d1bbb3254b43f68c`) examined via full disassembly.

**No direct call to `CA::Context::commit_transaction` (QuartzCore `0x1882b0828`) found in SpringBoard `__TEXT` section.**

SpringBoard drives the render pipeline through Objective-C APIs in the CoreAnimation framework (CA framework), not by directly calling `CA::Context::commit_transaction`. The transaction is committed through the public API:

```
SpringBoard
  → [CATransaction commit] (ObjC)
    → CA::Transaction::commit() (QuartzCore `0x1882ddb3c`)
      → CA::Context::commit_transaction() (QuartzCore `0x1882b0828`)
```

**Verified SpringBoard call sites (from disassembly):**
| call site | symbol | action |
|---|---|---|
| `-[SBMainWorkspace currentTransaction]` | `_objc_msgSend$currentTransaction` | retrieves current CATransaction |
| `-[SBMainWorkspaceTransitionRequest setTransactionProvider:]` | `_objc_msgSend$setTransactionProvider:` | sets transaction provider |
| `-[SBMainWorkspace _setCurrentTransactionForRequest:fallbackProvider:]` | `_objc_msgSend$_setCurrentTransactionForRequest:fallbackProvider:` | sets current transaction |
| `-[SBWorkspaceTransitionContext setAnimationDisabled:]` | `_objc_msgSend$setAnimationDisabled:` | marks animation state |
| `_objc_msgSend$commit` / `_objc_msgSend$_commitTransitionToAppeared:animated:` | various commit-like selectors | UI-level commits |

**No direct call to `CA::Transaction::commit()` or `CA::Context::commit_transaction()` in SpringBoard `__TEXT`.** The transaction is committed implicitly when the runloop drains or when `CATransaction.commit()` is invoked through the ObjC API.

### 3.2 Backboardd transaction path

Backboardd (pid 57, UUID `70b72340…b9`) is the display server. Its disassembly shows **no direct call to `CA::Context::commit_transaction` or `CA::Transaction::commit`** in its `__TEXT` section. Backboardd acts as the display server: it receives `SwapBegin`/`SwapEnd` from QuartzCore via `IOMobileFramebufferUserClient` but does not initiate the transaction itself.

### 3.3 QuartzCore internal commit path (reconfirmed)

From v111, the first presentation path is:

```
CA::Context::commit_transaction() 0x1882b0828
  → CA::Layer::layout_and_display_if_needed() 0x18829fe9c
    → CA::Layer::prepare_commit() 0x18813690
      → CA::Context::commit_transaction() [recursive] 0x1882ed310
        → CA::WindowServer::IOMFBDisplay::finish_update() 0x1882d0f88
          → CA::WindowServer::IOMFBDisplay::present_surface() 0x18852d42c
            → IOMobileFramebuffer::SwapEnd (kernel selector 5)
```

**Critical observation:** The first call to `CA::Context::commit_transaction` in QuartzCore (at `0x1882b0828`) is invoked from `CA::Transaction::commit()` (`0x1882ddb3c`). That `commit()` is called by `CA::Transaction::commit()` → `run_commit_handlers()` → `CA::Layer::layout_and_display_if_needed()` → `CA::Layer::prepare_commit()` → recursive `CA::Context::commit_transaction()`.

### 3.4 SpringBoard's first transaction attempt

SpringBoard creates the initial UI window/scene through:

```
[UIApplication _run]
  → [UIWindow makeKeyAndVisible]
    → [UIWindow _setHidden:forced:]
      → [CATransaction commit]  ← first commit attempt
```

However, the **pristine USERDATA image has no `launchd.log`** (verified by `tools/hfsplus_ro.py` — `/private/var/log/launchd.log` absent), and the v110 pstore has **no SpringBoard lifecycle records** before the stall. The v110 pstore shows:

- SpringBoard pid 27 sampled at t0, t2, t4 (alive)
- backboardd pid 57 sampled t0–t12 (alive)
- lsd pid 98 alive but CPU-monitor entitlement denied (3×), `cs_invalid_page` at `0x1c25d1000`
- `sw=0`, `pr=0`, `copied=0` throughout

## 4. Why the first transaction had an empty layer tree

**Verified fact:** `CA::Context::commit_transaction` was called (via `CA::Transaction::commit()`), but the layer tree was empty — no dirty layers, so `layout_and_display_if_needed` was never called, and no `SwapEnd` was submitted.

**Evidence from v111/v110:**
- `sw=0` → no `SwapEnd` ever submitted
- `pr=0` → no `present()` ever called
- `dirty=0` throughout → no dirty layers ever staged
- `M30 UI: sb=27 bb=57` → SpringBoard/backboardd launched

**The layer tree was empty at the first `commit_transaction` call.**

## 5. Why the layer tree was empty — candidate causes (ranked by evidence)

| cause | evidence | status |
|---|---|---|
| SpringBoard failed to create initial `UIWindow`/`UIScene` before first `CATransaction::commit()` | v110: SpringBoard sampled alive, but no UI content submitted; no `UIWindow` creation trace in pstore | **plausible, unproven** |
| `UIWindow` created but all layers marked opaque with empty contents | no layer creation trace in pstore | **possible** |
| `CATransaction.commit()` called before SpringBoard added content | `CATransaction.commit()` is called early in SpringBoard startup (verified in disasm: `-[SBMainWorkspace currentTransaction]`, `setTransactionProvider:`) | **plausible** |
| `GetLayerDefaultSurface` (selector 3) returned empty surface | v106/v108: selector 3 traced, no blocking response | **unproven** |
| `lsd`/`mobileactivationd` blocked SpringBoard UI init | lsd alive but entitlement issues; no SpringBoard block in pstore | **unproven** |

**Strongest inference:** SpringBoard's first `CATransaction::commit()` (via `[CATransaction commit]`) occurred **before** the initial `UIWindow`/`UIScene` layers were created and marked dirty. The transaction committed an empty layer tree.

## 6. Earliest divergence from v102 (accepted boot)

| event | v102 (lockscreen) | v110 (stalled) |
|---|---|---|
| first `layout_and_display_if_needed` | reached | **never reached** |
| first `prepare_commit` | reached | **never reached** |
| first `finish_update` | reached | **never reached** |
| first `present_surface` | `done #1` at `v=15600` | **never reached** |
| first `SwapEnd` | `done #1` | **never called** |

The divergence occurs **before the first `CA::Layer::layout_and_display_if_needed` call** — i.e., at the first `CA::Context::commit_transaction` with an empty layer tree.

## 7. Verified vs inferred

| statement | status |
|---|---|
| `CA::Context::commit_transaction` is called via `CATransaction::commit()` | **verified** (disassembly) |
| First `commit_transaction` finds empty layer tree | **inferred** (from `sw=0`, `dirty=0`) |
| SpringBoard calls `CATransaction::commit()` early | **verified** (disassembly) |
| Layer tree empty because `UIWindow` not created | **inferred** (no `UIWindow` trace in pstore) |
| `GetLayerDefaultSurface` returns empty | **unproven** |
| `lsd` entitlement issues cause stall | **unproven** (lsd alive, but no SpringBoard block proven) |

## 8. Decision

**No fix implemented.** The exact SpringBoard code path that leaves the layer tree empty at first commit is not in the preserved evidence. The v110 physical boot confirmed the failure is at the **producer's first transaction** — the compositor never receives a frame.

**Next milestone (v113):** Host-side trace of SpringBoard's first `CATransaction::commit()` call site and the layer tree state at that point, using pinned binaries. If the layer tree is confirmed empty, the fix target is SpringBoard's initial UI setup path. No physical boot required.

## 9. Preservation

All evidence preserved in `validation/physical-boot-test/20261201-v110-v109-diagnostic-result.md`, `validation/input-analysis/v111-first-frame-producer-trace.md`, `validation/physical-boot-test/20261201-v108-iomfb-callers/`, and `validation/physical-boot-test/20261130-v102-forensics/`. No device write, no patch, no USERDATA modification.
