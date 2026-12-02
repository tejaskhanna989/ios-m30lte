# v93 — 4-present vs 8-present evidence comparison

READ-ONLY comparison. No flash, reboot, partition write, or device modification
was performed for this report. Checkpoint: `e5f074e1` and `fc752c00`.

## 1. Artifact and boot-argument identity — no recoverable difference

| item | accepted v68 lockscreen boot | checkpoint boot |
|---|---|---|
| BOOT image | `629843b5…8c50` | **same hash read back from p12**: `629843b5…8c50` |
| kernel | `b5e3b704…16c163f83` | same (byte-identical BOOT) |
| payload | `5a4fc4b7…b060` | same |
| payload cmdline | `debug=0xc serial=3 cpus=6 keepsyms=1 maxmem=292 rd=emmcroot0 emmcroot=USERDATA emmcprobe=1 emmcwrite=1 a5fb_noconsole=1 a5fb_keep_on=1` | same, recomputed from payload header at `0x20800` |
| USERDATA release image | `5f2e2aa6…699b5` | same image was restored and full-readback verified (commit `0364cb37`) |

**Conclusion:** there is no preserved difference in BOOT bytes, kernel, payload,
or boot arguments. No runtime boot-argument log exists for either boot.

## 2. Framebuffer progression — the only hard behavioural difference

Accepted v68 (`7918d7b8…6128`, 151 records, 16,372 B):
- survives from `done #4`, then `done #5/#6/#7/#8`;
- three `SBERR objc[27]` SpringBoard duplicate-class warnings at `v=24000`;
- final `v=97800 sw=11 pr=8 copied=70761600 skip=25 dirty=0`.

Checkpoint (`eb76da29…54ca7`, 150 records, 16,372 B):
- every recoverable record is an FB heartbeat;
- from `v=13800 sw=5 pr=4 copied=40435200` to
  `v=103200 sw=5 pr=4 copied=40435200 skip=12 dirty=0`;
- **no** `done #5-#8`, no `present #5-#8`, no `SBERR`, no SpringBoard, no
  FrontBoard, no lsd, no CRASH/NSException record.

The checkpoint window *covers* the `v=24000` region where v68's SpringBoard
warnings appeared, and extends further (v=103200 vs v=97800). Therefore the
missing SpringBoard-class marker is **not explained simply by the ring having
wrapped past that point** — but duplicate-class warnings are non-fatal noise,
so their absence does not prove SpringBoard never launched.

## 3. Boot timing

Accepted v68: flash 05:57:11Z, reboot 05:57:33Z, first transient text 05:59:38Z,
lockscreen 06:07:50Z (~10 min), still present 06:22:49Z (~25 min).

Checkpoint: operator flash 13:28 IST (07:58 UTC) and resume; device returned to
TWRP after ~15 min per prior operator report. Pstore heartbeat horizon
`v=103200` (~28 min at the observed 600-vsync/10 s cadence) is slightly longer
than accepted v68's `v=97800` (~27 min). No visual lockscreen was reported for
the checkpoint boot.

## 4. Persistent state — the recoverable difference that matters

The USERDATA *image* was restored byte-exact, but the **live volume is not
static**. iOS mounts USERDATA read-write (`emmcwrite=1`) and each boot mutates
logs, caches, LaunchServices state and preference files.

- Immediately after restoration: full-volume readback SHA matched
  `5f2e2aa6…699b5`; the pristine image's 64 MiB head is `c013173e…191b69`.
- Before restoration, a read-only 64 MiB head hash was `5f8d3ab0…78f9d9`
  (the previously booted, mutated volume); this established that boots mutate
  the head region.
- Today, read-only, the USERDATA 64 MiB head is `aee533e8…54ec1b`, different
  from the pristine head `c013173e…191b69`. This proves the restored volume has
  diverged again through repeated boots since restoration.

The checkpoint boot therefore ran on a **post-boot-mutated** v68 volume, not the
pristine filesystem that produced the 8-present lockscreen in November.

## 5. Service startup / device state

- Accepted v68: `SBERR objc[27]` x3 indicates SpringBoard reached framework
  loading; no crash; lockscreen visually confirmed.
- Checkpoint: no SpringBoard/SBERR/FrontBoard/lsd records survive; no crash.
  Because the window covers the relevant `v` range, this is evidence against the
  *same* SpringBoard marker being emitted, but not proof of no SpringBoard.
- Device identity, bootloader, partition mapping and BOOT content are unchanged.
- Operator-controlled resume vs harness-controlled resume is a procedural
  difference with no preserved evidence of a boot-argument effect.

## 6. Did the 4-present boot stop before SpringBoard launch?

**UNVERIFIED.** Two possibilities remain and the preserved pstore cannot decide:
1. SpringBoard never reached the LaunchServices/framework stage, so no layers
   were staged and the panel stayed on the Apple-logo frame; or
2. SpringBoard was alive but stalled before producing durable records in the
   surviving window.

What is proven: presentation stopped at 4 presents / 40,435,200 bytes with
`dirty=0`, and no SpringBoard-authored content was composed.

## 7. Ranked remaining causes (evidence-based)

1. **LIKELY — mutated persistent USERDATA state.** The only confirmed changing
   input is the live volume; repeated boots have altered its head hash and
   necessarily its logs/caches/LS state. This explains why identical BOOT +
   identical release *image* no longer reproduces the accepted boot.
2. **LIKELY — LS/container reseed deadlock persists** (v91/v92 symbolication):
   SpringBoard/lsd stalls in LaunchServices database seeding. This is a runtime
   state failure that would be consistent with #1.
3. **UNVERIFIED — boot/runtime state outside USERDATA** (bootloader, BCB, NVRAM,
   device timing). No paired capture exists.
4. **RULED OUT by this comparison:** BOOT image difference, payload cmdline
   difference, framebuffer driver fault, touch, and simple pstore-window loss
   of the SBERR marker.

## 8. One minimal next experiment — no device write

Read-only extraction of `/var/log/launchd.log` (and, if present, the LS database
state marker) from the **current USERDATA** using the existing read-only HFSX
catalogue tool `tools/m30_hfsx_read.py`, then compare its SpringBoard/lsd/LS
startup lines against the preserved v73/v68 launchd evidence. This tests cause
#1 directly without flashing, rebooting, or modifying any partition.

Do **not** apply another kernel patch until that log comparison identifies a
kernel-level cause.
