# Today's fastest route to visible native iOS startup (2026-11-29)

## Evidence-backed blocker

The framebuffer is **not** the blocker. In commit `85bd0c52` the pruned USERDATA
boot reached `sw=6 pr=5 copied=50,544,000 done=5` — 5 completed presents, more
than v87 (3 presents / 30.3 MB) and closer to accepted v68 (8 presents / 70.7 MB).
`backboardd` created the 1080x2340 BGRA surface and staged/presented normally.
What never appeared is **SpringBoard-driven content**: 0 `SBERR`, 0
`SpringBoard`, 0 `FrontBoard`, 0 scene records in 182 XNU records. The 0457 FBT
logger then hit its 40-line budget and truncated the tail, so the boot cannot
answer whether SpringBoard ever published its FrontBoard service.

The earliest unverified transition is still SpringBoard's
`bootstrap_check_in` of `com.apple.frontboard.systemappservices`
(`validation/input-analysis/v82-springboard-lockscreen-dependency-map.md`,
Stage 4). But no new diagnostic is needed to test the cheapest hypothesis:

## Single highest-value variable: the BOOT image

- The only configuration that ever produced a native lockscreen is
  **BOOT `629843b5…` + v68-release rootfs `5f2e2aa6…`** (lockscreen at
  ~10 min, commit v68).
- The device currently runs **BOOT `75b4318e…` (v87)**, an unproven line that
  never produced SpringBoard frames (v87: 3 presents; pruned USERDATA + v87:
  5 presents). v82/v84 show that even logging-only BOOT deltas changed the
  failure mode, so the BOOT axis is not inert.
- The currently flashed USERDATA is built from the **same v68 release image**
  (`5f2e2aa6…`), with only 68 optional launchd plists and 4 exclusive daemons
  removed. It is the closest data volume to the accepted baseline ever tested.
- v81 tested accepted BOOT with **v79** USERDATA and failed; that USERDATA was
  materially different (lsd/MCM rework). It does not falsify the same BOOT with
  the v68-derived pruned volume.

The accepted v68 BOOT image is present locally and hash-verified:
`validation/ios-candidate-v68-out/ios-boot.img`, SHA-256
`629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50`, size
16,314,368 bytes (7,966 x 2048-byte sectors). Original BOOT backup remains
`469c12d2…441e78`.

## Test plan (single boot, <= 10 minutes, no USERDATA change)

**Requires separate explicit authorization for a BOOT-only flash.** No
USERDATA/SYSTEM/RECOVERY write. No fastboot. Original BOOT backup untouched.

1. Verify device in TWRP: `m30lte`, `M305FDDU8CVK1`, serial `320081735bb166a3`.
2. Verify BOOT partition: `/dev/block/by-name/BOOT`, 33,554,432 bytes; verify
   backup hash `469c12d2…`.
3. `heimdall flash --BOOT <v68 image> --no-reboot` (BOOT only).
4. Read back exactly 7,966 sectors and compare SHA-256 to `629843b5…`.
5. Boot once. Observe the physical screen for **at most 10 minutes** (v68's
   lockscreen appeared at ~10 min). No six-hour passive wait.
6. Milestone for today: **visible, genuine iOS UI beyond the Apple logo** —
   ideally the lockscreen; any SpringBoard-drawn frame counts as the earliest
   interface milestone. Record timestamp and what is visible.
7. If still Apple logo at 10 min, return to TWRP and pull pstore. The v68
   kernel has no 0457 logger, so the full 16 KB ring survives — this gives a
   decisive answer on Stage 4 without writing any new patch.
8. Restore original BOOT only with separate authorization.

## Why this is fastest

- No new build, no new patch, no CI run, no USERDATA write.
- BOOT flash + readback < 3 min; observation <= 10 min; pstore pull < 1 min.
- Directly tests the only variable with a known-good visible outcome.
- Failure still produces the missing evidence (full-ring Stage 4 record).

## Explicit non-goals today

No touch work, no app/service work, no partition writes beyond the authorized
BOOT-only flash, no claim of lockscreen success from framebuffer counters.
