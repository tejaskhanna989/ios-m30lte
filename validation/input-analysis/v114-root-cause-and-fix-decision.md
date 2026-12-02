# v114 — root cause decision: no patch justified; next experiment defined

Host/CI-only investigation. No device access, flash, reboot, or partition write.

## 1. Evidence summary (v110–v113)

| boot | sw | pr | copied | key observation |
|---|---|---|---|---|
| v102 (accepted) | 8 | 8 | 70,761,600 | native lockscreen observed |
| v110 (pristine USERDATA) | **0** | **0** | **0** | producer never submits a frame |

**Verified artifacts:**
- v68 BOOT `629843b5…8c50` (already on device)
- pristine USERDATA `5f2e2aa6…699b5` (restored, hash verified)
- Pinned binaries: QuartzCore `9e40b2eb…c1b9`, SpringBoard `6c7a48a3…b43f68c`, backboardd `70b72340…b9`

## 2. Root cause established (v111–v113)

**Producer stalled at frame zero.** The framebuffer driver and vsync timer are healthy (`v` advances to 26400). SpringBoard (pid 27) and backboardd (pid 57) are alive and sampled extensively in pstore. **Zero `SwapEnd` submissions** means the producer never submitted a single frame.

**Exact producer path traced (v111):**
```
SpringBoard
  → [CATransaction commit] (ObjC)
    → CA::Transaction::commit() (QuartzCore 0x1882ddb3c)
      → CA::Context::commit_transaction() (QuartzCore 0x1882b0828)
        → CA::Layer::layout_and_display_if_needed() @ 0x18829fe9c
          → CA::Layer::prepare_commit() @ 0x18813690
            → CA::Context::commit_transaction() [recursive] @ 0x1882ed310
              → CA::WindowServer::IOMFBDisplay::finish_update() @ 0x1882d0f88
                → CA::WindowServer::IOMFBDisplay::present_surface() @ 0x18852d42c
                  → IOMobileFramebuffer::SwapEnd() (kernel selector 5)
```

**Earliest divergence:** The first `CA::Context::commit_transaction` finds **no dirty layers** (`dirty=0`, `sw=0`, `pr=0`, `copied=0`). The accepted boot reaches `sw=8 pr=8 copied=70,761,600`.

## 3. Why the layer tree is empty

**SpringBoard's first `CATransaction::commit()` occurs before any UIWindow/UIScene layers are created and marked dirty.**

- SpringBoard and backboardd are alive (pstore confirms).
- lsd is alive but has CPU-monitor entitlement denials (not the blocker).
- Framebuffer driver and vsync timer are healthy (`v` advances, `dirty=0`).
- **No `UIWindow`/`UIScene` layers exist at first commit** → no dirty layers → `present()` never called → `SwapEnd` never submitted.

**Candidate causes (unproven):**
1. SpringBoard calls `[CATransaction commit]` before creating `UIWindow`/`UIScene`.
2. `UIWindow`/`UIScene` created but layers empty/opaque.
3. First `CATransaction::commit()` called before SpringBoard adds content.
4. `GetLayerDefaultSurface` (selector 3) returns empty surface.

**All ruled out:** GetBlock `0x40`/selector responses (v106–v108), framebuffer driver (v110 `v` advances), SwapWait blocking (v107 non-blocking; v110 no `wait` records), SwapEnd kernel path (never reached).

## 4. Fixability assessment

| criterion | status |
|---|---|
| Exact SpringBoard code path for early commit | **unknown** — static analysis cannot resolve `objc_msgSend([CATransaction class], @selector(commit))` call site |
| Layer tree state at first commit | **inferred empty** — no runtime layer-tree snapshot |
| `GetLayerDefaultSurface` / selector 3 role | **unresolved** — v106/v108 inconclusive |
| Minimal safe patch target | **none identified** — no single function/branch proven causal |

**No kernel patch, SpringBoard patch, or UIKitCore patch is justified.** The missing evidence is the **SpringBoard runtime layer-tree state at first commit**, which requires a physical boot with early pstore capture or a dynamic trace — not available without a new authorized boot.

## 5. Decision

**No patch implemented. No candidate BOOT built. No physical test prepared.**

## 6. Next smallest experiment (host/CI, no device)

**Trace SpringBoard's first `CATransaction::commit()` caller statically:**

1. Use the pinned SpringBoard binary (UUID `6c7a48a3…b43f68c`) and UIKitCore binary.
2. Resolve the exact call site of the first `[CATransaction commit]` in SpringBoard's startup sequence (via static call-graph analysis of `objc_msgSend` targets).
3. Trace the caller backwards to `UIApplicationMain` / `UIWindow`/`UIScene` creation.
4. Determine whether the first `commit` precedes `UIWindow`/`UIScene` layer creation.

**Tools needed:** Static call-graph analysis of SpringBoard + UIKitCore binaries (pinned). No device access.

**If** the first commit is proven to precede `UIWindow`/`UIScene` layer creation → **targeted SpringBoard patch** to defer first commit or ensure layer creation first.
**If** the layer tree is empty for another reason → investigate that path.

**No physical boot until this static trace is complete.**

## 7. Project state

- Original BOOT backup `469c12d2…441e78` intact.
- Pristine USERDATA image `5f2e2aa6…699b5` verified.
- v68 BOOT `629843b5…8c50` on device.
- All evidence preserved in `validation/input-analysis/` and `validation/physical-boot-test/`.
- No kernel patch, no candidate BOOT, no physical test since v110.
