# v88 — Earliest divergence: accepted v68 vs 2026-11-29 complete-v68 boot

READ-ONLY. No device access, reboot, flash, partition write or patch applied.
This is a focused comparison, not a new broad audit.

## Evidence compared

| Item | Accepted v68 lockscreen boot | 2026-11-29 complete-v68 boot |
|---|---|---|
| Pstore raw | `validation/physical-boot-test/20261125-ios-v68-boot/raw/pmsg-ramoops-0`, 16,372 B, SHA `7918d7b8…6128`, 151 records, `clean=False` | `validation/physical-boot-test/20261129-post-restore-pstore/pmsg-ramoops-0.bin`, 16,372 B, SHA `76d32863…592f6`, 169 records, `clean=False` |
| BOOT image | `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50` (kernel `b5e3b704…16c163f83`, payload `5a4fc4b7…b060`) | same BOOT still installed; prefix hash `629843b5…8c50` read back before and after restoration |
| USERDATA | release `44905109656`, image `5f2e2aa6…699b5` | byte-exact restoration of the same image; full readback SHA `5f2e2aa6…699b5` (commit `0364cb37`) |
| Visual outcome | user-confirmed persistent iOS lockscreen at 06:07:50Z, still at 06:22:49Z (`observation.txt`) | no visual lockscreen reported; device returned to TWRP |

Both boots therefore used the **same BOOT bytes and the same USERDATA bytes**. No
supported source/build/config difference between the two boots exists; the
accepted build is not byte-reproducible from the current tree (v85/v86), but
that does not affect the image actually booted on either date.

## Surviving windows (ring wrapping)

Both rings are 16,372 B and `clean=False` (wrapped at the head). The windows are
not identical:

- Accepted v68 surviving records begin at `done #4` and are dominated by ~138
  periodic heartbeat records out to `v=97800`; its early ABI/service records
  were rotated out (explicitly noted in `analysis.txt`).
- Today's surviving records begin at a wrapped service record and include
  `securityd`, `lsd`, `SWEET FB:`, `M30 FB: ABI sel=`, presents #1–#4, `done
  #5`/`#6`, and heartbeats only to `v=36600`.

Consequence: early service-startup differences cannot be compared reliably;
the accepted window lost them. However, today's window **does** cover the
`v≈24000` / pr=6 region where the accepted window showed its decisive SpringBoard
marker, so the key comparison below is valid.

## Earliest demonstrable divergence

Accepted v68, records `[020]`–`[029]`:

```
[020] v=24000 sw=9 pr=6 copied=50544000
[021] SBERR objc[27]: Class MSDPreferencesFile ... MobileStoreDemoKit + SpringBoar
[022] SBERR objc[27]: Class MSDLogModel ... MobileStoreDemoKit + SpringBoardPlugin
[023] SBERR objc[27]: Class MSDTestPreferences ...
[024] v=24600 sw=9 pr=6 copied=50544000
[025] done #7 copied=10108800
[027] done #8 copied=10108800
[029] v=25200 sw=11 pr=8 copied=70761600 skip=25
```

Today's boot, records `[115]`–`[119]` and `[168]`:

```
[115] done #5 copied=10108800
[117] done #6 copied=10108800
[119] v=7200 sw=7 pr=6 copied=60652800 skip=18 dirty=0
 ...
[168] v=36600 sw=7 pr=6 copied=60652800 skip=18 dirty=0
```

There are **no** `SBERR`, `SpringBoard`, `FrontBoard`, `NSException`, `SMP` or
`M30 UI` records in today's full window, and the framebuffer never advances past
`pr=6` / 60,652,800 bytes. The earliest evidence-supported divergence is
therefore **between pr=6 and pr=8**: in the accepted boot SpringBoard reached a
framework-load point (duplicate-class warnings) and two further presents were
submitted; in today's boot neither happened inside a window that covers that
same vsync range.

## Are the missing two presents causal?

No. They are **consequential/correlated markers**, not the cause. Framebuffer
heartbeats continue with `dirty=0`; the driver is idle because no new layer was
staged, not because the copy path failed. v82 §3.5 states that the two extra
frames in the accepted boot are exactly the ones that paint the lock screen over
the boot logo. The present gap is the last observable symptom of upstream
content starvation.

## Ranked plausible causes

1. **LIKELY — SpringBoard did not reach the framework-load / scene path.**
   Supported by absence of the accepted boot's `SBERR objc[27]` marker and the
   missing pr=7/pr=8 transitions in a comparable window. The exact failing call
   is unobserved (FrontBoard service publication / scene creation remains a
   visibility gap).
2. **UNVERIFIED — boot-time runtime/device state.** BOOT and USERDATA bytes are
   identical, so any remaining difference must be runtime state (bootloader,
   NVRAM/BCB, timing, activation/container state) that no capture records.
3. **NON-CAUSAL / RULED OUT by this comparison:** BOOT content, USERDATA pruning
   or content (complete image reproduces the earlier pruned result), framebuffer
   driver, touch, `sel 10` rejections, `driverkitd`/`syncdefaultsd` crashes, IRT
   state, FBT truncation, duplicate-class warnings themselves.

## Ring-wrapping assessment

Wrapping **does not** invalidate the key finding: today's window spans
`v=3600..36600`, including the accepted boot's `v=24000` marker region. It
**does** prevent conclusions about earlier bootstrap/service differences, and
it prevents proving whether SpringBoard ever started in today's boot (no `M30
UI` heartbeat survived, but early records were partially present).

## Smallest actionable next experiment (NOT performed)

Use the existing bounded diagnostic patches `0455-m30-lockscreen-diag.patch`
and `0456-m30-uihb-ring-budget.patch`: build a CI BOOT candidate with
`m30sblockdiag=1`, keeping USERDATA and all other partitions unchanged, then
(only with explicit authorization) flash BOOT only, boot once, and pull pstore
after ~3–6 minutes. The sampler is disabled by default, capped by 0456, and
samples `SpringBoard,backboardd` into durable pmsg. This would show whether
SpringBoard threads are alive at scene creation and where they are blocked —
the one question the current evidence cannot answer. No speculative SpringBoard
or UIKit patch is justified first.

## Uncertainties / exactly what is missing

- Exact failing call or exception reason in SpringBoard/FrontBoard.
- Bootstrap publication / `bootstrap_check_in` record for
  `com.apple.frontboard.systemappservices`.
- Boot-time volume identity and runtime state; no capture records them.
- Whether SpringBoard started at all in the 2026-11-29 boot.

No physical action was taken for this report. Existing artifacts are preserved.
