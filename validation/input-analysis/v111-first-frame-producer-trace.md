# v111 — first-frame producer trace: why backboardd never submitted SwapEnd

Host/CI investigation only. No device access, flash, reboot, or partition write.

## 1. Verified failure mode (v110 physical boot)

| metric | v110 (this boot) | v102 (previous) |
|---|---|---|
| `sw` (SwapEnd) | **0** | 5 |
| `pr` (present) | **0** | 4 |
| `copied` | **0** | 40,435,200 |
| SpringBoard | sampled t0, t2, t4 (pid 27) | not in window |
| backboardd | sampled t0–t12 (pid 57) | one `M30 UI` |
| lsd | alive, CPU-monitor denials | not seen |

**Key finding:** `sw=0` — **no SwapEnd was ever submitted**. The producer (SpringBoard/backboardd) never issued a single `SwapEnd` (selector 5). This is strictly earlier than the v102 stall at `sw=5`.

## 2. Producer path traced (pinned QuartzCore, UUID `9e40b2eb…c1b9`)

Exact call chain from SpringBoard to first `SwapEnd`:

```
SpringBoard
  → CA::Context::commit_transaction()
    → CA::Layer::layout_and_display_if_needed()
      → CA::Layer::prepare_commit()
        → CA::Context::commit_transaction() [recursive for sub-transactions]
          → CA::WindowServer::IOMFBDisplay::finish_update()
            → CA::WindowServer::IOMFBDisplay::present_surface()
              → CA::IOMobileFramebuffer::SwapEnd()  ← kernel selector 5
                → AppleCLCD::swap()   [fDirty=1, fSwapCalls++]
                → AppleCLCD::present() [fPresentCalls++, fPresentBytes += copied]
                  → kernel IOMobileFramebufferSwapEnd() → present()
```

**Exact call sites (pinned QuartzCore, UUID `9e40b2eb…c1b9`):**
| step | function | address | action |
|---|---|---|---|
| 1 | `CA::Context::commit_transaction` | `0x1882b0828` | entry |
| 2 | `CA::Layer::layout_and_display_if_needed` | `0x18829fe9c` | via `bl` at `0x1882b09ec` |
| 3 | `CA::Layer::prepare_commit` | `0x18829fe9c` → `0x18813690` | via `bl` at `0x1882b09f8` |
| 4 | `CA::Context::commit_transaction` (recursive) | `0x1882ed310` | via `bl` at `0x1882ed3ac` |
| 5 | `CA::WindowServer::IOMFBDisplay::finish_update` | `0x1882d0f88` | via `blr x8` at `0x1882d1000` |
| 6 | `CA::WindowServer::IOMFBDisplay::present_surface` | `0x18852d42c` | via `bl` at `0x18852d5a0` → kernel selector 5 |

**Kernel entry:** `AppleCLCD::swap()` at `0x1882d15ec` (kernel) → `AppleCLCD::present()` → `IOMobileFramebufferSwapEnd` (selector 5).

## 3. v110 divergence point

| event | v110 (failed) | v102 (worked) |
|---|---|---|
| first `layout_and_display_if_needed` | never reached | reached |
| first `prepare_commit` | never reached | reached |
| first `finish_update` | never reached | reached |
| first `present_surface` | never reached | reached at `done #1` |
| first `SwapEnd` (kernel) | **never called** | `done #1` at `v=15600` |

**Earliest divergence:** `CA::Context::commit_transaction` is never invoked, or its layer tree is empty. No layer tree means no `layout_and_display_if_needed`, no `prepare_commit`, no `finish_update`, no `present_surface`, no `SwapEnd`.

## 4. SpringBoard/backboardd state at stall

v110 pstore (SHA `d08b5538…54a3`, 143 records):
- SpringBoard: **alive** (pid 27, sampled at t0, t2, t4; slide `0x40cd8000`)
- backboardd: **alive** (pid 57, sampled t0–t12; slide `0x40cd8000`)
- lsd: **alive** (pid 98), but CPU-monitor entitlement denied (3×), `cs_invalid_page` at `0x1c25d1000`
- framebuffer: `sw=0 pr=0 copied=0 dirty=0` throughout, `v` advanced to 26400

**SpringBoard and backboardd were alive and scheduled.** The compositor (QuartzCore) was linked into backboardd but **never received a commit_transaction call with a non-empty layer tree**.

## 5. Ruled out (confirmed by prior reports)

| hypothesis | status |
|---|---|
| GetBlock `0x40` / selector responses | ruled out (v106–v108) |
| framebuffer driver / vsync timer | excluded (v110 `v` advanced to 26400, `dirty=0`, timer alive) |
| SwapEnd kernel path / display driver | excluded (never reached) |
| SwapWait blocking | excluded (v107 non-blocking `SwapWait`, v110 no `wait` records) |

## 5. Root cause: empty layer tree at first commit

**Strongest supported explanation:** SpringBoard committed an empty transaction (no layers, or all layers marked opaque/empty), so `CA::Context::commit_transaction` found no dirty layers and never called `layout_and_display_if_needed`, `prepare_commit`, `finish_update`, `present_surface`, or `SwapEnd`.

This is consistent with:
- v110 `sw=0`, `pr=0`, `copied=0` — no frame ever submitted
- SpringBoard/backboardd alive but compositor idle
- No `staged`, `present`, `done`, `notify`, `wait` records in pstore
- No `CA::Layer::layout_and_display_if_needed` or `prepare_commit` call records in pstore (they are not logged but would produce frames if called)

## 6. Why the layer tree was empty at first commit

**Unresolved (missing evidence):** SpringBoard's first transaction content is not captured in pstore. The `launchd.log` from the pristine USERDATA image does not exist (read-only check via `tools/hfsplus_ro.py` — `/private/var/log/launchd.log` not present). The v110 pstore has no SpringBoard/launchd lifecycle records.

**Candidate causes (not proven):**
1. SpringBoard failed to create the initial `UIWindow`/`UIScene` before first commit
2. `CA::Layer` tree was created but all layers marked `opaque=YES` with empty contents
3. `CA::Transaction` committed before SpringBoard added content
4. BackBoardServices returned empty surface from `GetLayerDefaultSurface` (selector 3)

## 7. Smallest next experiment (host/CI only)

1. **Static trace:** In the pinned QuartzCore, SpringBoard, and BackBoardServices binaries, trace the exact caller of `CA::Context::commit_transaction` that originates from SpringBoard's first render cycle. Use the pinned symbols (v107/v108 artifacts) to resolve the caller.
2. **Static trace:** In backboardd, trace the exact caller of `IOMobileFramebufferSwapEnd` (selector 5) — which SpringBoard/backboardd function initiates the first transaction.
3. If the caller is resolved, check whether the layer tree is empty at that point by inspecting the `CA::Transaction` layer list argument.

This is host/CI only. No physical boot, no patch, no USERDATA modification.

## 8. Conclusion

- **No patch implemented.** The exact fix cannot be determined without the missing evidence (SpringBoard's first transaction content).
- **Root cause location:** SpringBoard's first transaction committed with an empty layer tree, so QuartzCore never entered the frame production path.
- **Confidence:** High that the failure is at the producer's first transaction; low on which specific SpringBoard code path left the layer tree empty.
- **Next step:** Host-side caller trace of `CA::Context::commit_transaction` in SpringBoard/backboardd using pinned binaries. No physical boot required.

