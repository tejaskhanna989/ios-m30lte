# v110 — diagnostic boot result: producer stalled from frame zero

**Device:** Samsung Galaxy M30 SM-M305F (`m30lte`), serial `320081735bb166a3`, bootloader `M305FDDU8CVK1`.  
**BOOT:** accepted v68 `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50` (already installed).  
**USERDATA:** pristine `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5` (verified read-back).  
**Physical test:** authorized BOOT-only flash, single boot ~10 min, pstore pulled read-only in TWRP.

No USERDATA, SYSTEM, RECOVERY write. Original BOOT backup `469c12d2...441e78` intact.

## Pstore result (SHA-256 `d08b5538527b49924c767275205d8f147cc85902b18b6c9f5cb6a991a75054a3`)

| metric | v102 (pristine USERDATA) | v110 (this boot) |
|---|---|---|
| `sw` (SwapEnd) | 5 | **0** |
| `pr` (present) | 4 | **0** |
| `copied` | 40,435,200 | **0** |
| `dirty` | 0 | 0 |
| SpringBoard | not sampled in pstore window | **sampled at t0, t2, t4** (pid 27, slide 0x40cd8000) |
| backboardd | sampled once at `M30 UI` | **extensively sampled** (t0–t12, pid 57, slide 0x40cd8000) |
| lsd | not seen | **pid 98, CPU monitor entitlement denied** (3×), cs_invalid_page at 0x1c25d1000 |
| framebuffer heartbeats | `v=16200` final, `sw=5 pr=4 copied=40,435,200` | `v=26400` final, **sw=0 pr=0 copied=0** |

## Key finding

**Zero swaps, zero presents, zero bytes copied** — the framebuffer never received a single frame. The producer (SpringBoard/backboardd) never submitted a single `SwapEnd`. This is a **strictly earlier failure** than v102 (which reached `sw=5 pr=4`).

SpringBoard and backboardd were both alive and sampled extensively:
- SpringBoard pid 27, slide 0x40cd8000, sampled at t0, t2, t4
- backboardd pid 57, slide 0x40cd8000, sampled at t0–t12
- lsd pid 98 alive but CPU monitor entitlement denied (3×), cs_invalid_page at 0x1c25d1000

## Hypothesis assessment

| hypothesis | v110 evidence | status |
|---|---|---|
| LS-seeding deadlock (v91–v95) | lsd alive but entitlement issues; SpringBoard alive | **not contradicted**, but no LS-specific wait seen in pstore |
| QuartzCore/IOSurface producer failure | backboardd alive, never submitted SwapEnd | **consistent** — producer path stalled before first SwapEnd |
| framebuffer/display path | heartbeats firing, `dirty=0`, `v` advancing | **excluded** — display timer alive, driver not the stall point |
| GetBlock 0x40 / selector responses | ruled out in v106/v108 | **ruled out** |

## Conclusion

The producer (SpringBoard/backboardd/CARenderServer) **never submitted a single frame**. The stall is at the **compositor startup**, before the first `SwapEnd`. The LS-seeding hypothesis remains possible but no LS-specific wait is visible in this pstore; the compositor simply never produced a frame.

## Next smallest experiment

Host-side: trace the exact function in QuartzCore that should call `IOMobileFramebufferSwapEnd` during early compositing (using the pinned binaries and symbols from v107/v108). Identify the first caller that should invoke `SwapEnd` and why it isn't reached. No physical boot required.

No fix is implemented. No lockscreen claim is made. Original BOOT backup and pristine USERDATA preserved.
