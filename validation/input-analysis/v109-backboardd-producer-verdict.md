# v109 — fifth SwapEnd producer path: exact cause NOT established, no patch

Host/CI only. No device access, flash, reboot, partition write, kernel patch or
candidate build. Evidence preserved under
`validation/physical-boot-test/20261130-v102-forensics/` and
`validation/physical-boot-test/20261201-v108-iomfb-callers/`.

## 1. Correction to the stated premise

The fifth `SwapEnd` **did** complete a presentation. From the raw v102 event
order: `staged #1..#4`, `present #1..#4`, `done #1..#4`, then heartbeat
`v=6000 sw=5 pr=4 copied=40435200 skip=12 dirty=0`. `fSwapCalls` (`sw`) counts
SwapEnd submissions; `fPresentCalls` (`pr`) counts vsync flushes. Swaps coalesce
before a flush, so five submissions can yield four presents. `done #4` reports
`copied=10108800` — a full 1080x2340 BGRA frame. Therefore there is no "missing
fifth presentation" to fix; the fifth frame was shown as present #4. What
actually stopped is that **no sixth SwapEnd was submitted**.

## 2. Producer path traced (pinned QuartzCore, hashes/UUIDs in v107/v108)

- `CA::WindowServer::IOMFBDisplay::present_surface` (`0x18852d42c`) updates
  colour/brightness, loads the framebuffer client from `this+0x318` and calls an
  ObjC selector stub at `0x18dbcc3f4` (the swap_end send). Its error branch at
  `0x18852d5bc` only logs `"present_surface: swap_end returned error 0x%x"` and
  continues.
- `CA::WindowServer::IOMFBDisplay::finish_update` (`0x1882d0f88`) has the same
  `"display %u swap_end returned error"` logging path (`0x1882d3060`).
- In our kernel all SwapEnd calls returned `kIOReturnSuccess` (`SWEET FB ...
  sel 5 ... -> 0x0`), `dirty=0`, `power=0`, `cl=1`, and notify mask `0x0` —
  identical notify behaviour to the accepted boot, which continued to eight
  presents. There is no driver error, no power-off and no wait left outstanding
  (`wait #8 token=4 before=3 done=3` completed).
- v108 established that the GetBlock `0x40` lead is unsupported and is not
  revisited.

## 3. Earliest divergence against the accepted boot

| event | accepted v68 | v102 reproduction |
|---|---|---|
| after `done #4` | `done #5`, `done #6`, then `sw=9 pr=6 copied=50544000` | none |
| SpringBoard marker | `SBERR objc[27]` duplicate-class warnings at `v=24000` | no SBERR record at all |
| final | `sw=11 pr=8 copied=70761600`, stable lockscreen | `sw=5 pr=4 copied=40435200`, Apple logo |

The first observable difference is **not** in the framebuffer counters at the
fifth swap (both boots had full frames) but in what happens afterwards: the
accepted boot's SpringBoard reached framework loading and more frames were
submitted; the reproduction produced neither. `notify mask=0x0` occurs in both,
so it cannot explain the difference. The vsync timer kept firing in both.

## 4. Strongest supported explanation and its limit

Most likely: backboardd stopped because the upstream producer
(SpringBoard/CARenderServer) stopped supplying new frames — consistent with the
LaunchServices seeding/first-boot deadlock documented in v91-v95. This is an
**inference**, not a proof for this boot: no `launchd.log` or SpringBoard/lsd
state was captured during the v102 boot. The only preserved launchd prefix
(`20261130-userdata-launchd-compare/current-launchd-prefix.log`, SHA
`9d86da27…82cf3`) comes from a *different, mutated* volume and ends at
`16:12:32`; it cannot be mapped onto the v102 pstore timeline. The pristine
image was checked read-only (`tools/hfsplus_ro.py`): `/private/var/log` has no
`launchd.log`, so no pre-seeded state exists there either.

## 5. Decision

**No root-cause fix is justified and none was implemented.** The framebuffer,
the fifth swap and the selector responses are excluded as the failing point.
The exact function/condition that stopped the producer is not in the preserved
evidence; guessing a patch would violate the strict scope. No claim is made that
the lockscreen is fixed or that SpringBoard visibility is proven.

## 6. Smallest next experiment

Capture the producer state on the *same* configuration: one authorized boot of
verified v68 BOOT + verified pristine USERDATA, with (a) an early pstore pull at
~2 min and (b) a read-only `/private/var/log/launchd.log` extraction immediately
after returning to recovery. Align `SpringBoard`/`lsd` lifecycle events with the
heartbeat where `sw` freezes at 5. If SpringBoard is blocked in the LS seeding
wait at that point, the deadlock is confirmed and the existing v95-v100 analysis
becomes the fix target; if SpringBoard is alive, the remaining candidates are
the QuartzCore commit scheduler and the IOSurface producer, to be traced with
the same captured logs. No kernel patch until that alignment exists.
