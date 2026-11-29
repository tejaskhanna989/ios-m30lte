# Read-only recovery/boot assessment — 2026-11-29

One consolidated READ-ONLY session on the physical M30 in TWRP. No flash,
write, erase, format, wipe, repartition, restore, reboot, Fastboot, Heimdall
flash, or Smart Switch action was performed. Diagnostics that failed were
recorded and skipped.

## 1. Identity and boot state
- `ro.product.model` = Samsung Galaxy M30; `ro.product.device` = `m30lte`;
  manufacturer/brand = samsung; bootloader = `M305FDDU8CVK1` (U8, not U1);
  serial matches the previously recorded M30 (serial intentionally not
  repeated in this committed report).
- Recovery is OrangeFox/TWRP R11.1, build 2021-07-30, Android property
  `ro.build.version.release` = 16.1.0; `ro.twrp.boot` is unset in this build.
- `getprop ro.boot.mode` is empty; `ro.bootmode` = unknown.
- Current `/proc/cmdline` (recovery kernel) includes `bootmode=2`,
  `androidboot.odin_download=1`, `androidboot.bootloader=M305FDDU8CVK1`,
  `androidboot.serialno=<M30 serial>`, `bootmode=2`, `androidboot.em.model=SM-M305F`.
  This is the recovery kernel's cmdline; it is evidence that the boot we are
  inspecting came through Download/Odin state, not a normal Android boot.
- ADB state = `recovery`; Download Mode was not re-entered during this session.

## 2. Partition mappings and capacities (read-only)
by-name -> block device -> bytes:
- BOOT -> mmcblk0p12 -> 33,554,432
- RECOVERY -> mmcblk0p13 -> 39,845,888
- SYSTEM -> mmcblk0p20 -> 3,992,977,408
- USERDATA -> mmcblk0p28 -> 57,038,340,096
- MISC -> mmcblk0p11 -> 2,097,152
`/proc/partitions` matches these: p12 32,768 blocks, p13 38,912, p20 3,899,392,
p28 55,701,504 (512-byte blocks). PIT previously downloaded read-only showed
BOOT id12, RECOVERY id13, SYSTEM id20, USERDATA id28 with matching offsets.

## 3. Mount state, signatures, accessibility
- No USERDATA/SYSTEM/BOOT/RECOVERY mount active. TWRP log says:
  `Unable to mount '/data' ... current file system: 'hfsplus'`.
- Current recovery kernel has no HFS support (`/proc/filesystems` has no hfs),
  and `fsck.hfsplus` is absent. USERDATA is therefore only readable raw.
- Signatures read raw: BOOT and RECOVERY both start with `ANDROID!`;
  SYSTEM offset 1080 = `0xef53` (ext4 magic); USERDATA offset 1024 = bytes
  `48 58` ("HX"), HFSX signature, version 5. Filesystem structure is intact.
- `e2fsck` and `blkid` exist in recovery; no checks were run against any
  partition to avoid even read-only filesystem utilities touching metadata.

## 4. Logs / pstore
- `/sys/fs/pstore/pmsg-ramoops-0`: 3,000 bytes, SHA-256
  `f45a42e8a2028f755f1169f094eef3f62a7e6cbcbbb138c6e30a705a0cbb8815`,
  36 records, `clean=True`. Contents are exclusively TWRP `adbd` functionfs
  messages. **0 XNU, 0 SpringBoard, 0 FBT, 0 CRASH records.**
- `/proc/last_kmsg`: 2 MiB, belongs to the current Linux recovery kernel;
  grep found no `M30 XNU`, `arm_init`, `device_tree.c`, `AppleCLCD` or
  `SpringBoard`; the only "panic" hit is `soft_panic=1` in watchdog init.
- `/tmp/recovery.log` is OrangeFox UI/log output; `/cache/recovery/last_log.gz`
  and `log.gz` exist and were decompressed read-only; `/cache/recovery/intent`
  is 1 byte. No boot-failure command is recorded there.

## 5. BOOT image still present
- Full BOOT partition (33,554,432 B) SHA-256 = `26cd13626fc81bc9814128d653c6ad88e78bd0958b50e2cac9de29e4318f5442`.
- First 16,314,368 B of BOOT SHA-256 =
  `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50`,
  byte-exact match to the accepted v68 BOOT image. The full-partition hash
  differs from the original Android backup only because the v68 image is
  shorter and the tail padding differs.
- Original BOOT backup on host remains `469c12d2…441e78` (verified earlier).

## 6. Failed transfer: could USERDATA have changed?
- Heimdall failed at 0% with `Failed to confirm end of file transfer sequence`,
  `USERDATA upload failed`, `Failed to send end session packet`. No successful
  transfer or write was confirmed.
- USERDATA still has an intact HFSX signature. First 64 MiB hash on device =
  `5f8d3ab0c86f5460b3e16812487f0ee2e561b45d7a4572b5295316d04c78f9d9`;
  complete v68 image prefix = `c013173e…191b69`; pruned image prefix =
  `8ceabd3c…61044`. None match, which is expected after iOS mounted and
  journaled the filesystem during earlier boots; it therefore cannot be used
  as proof of a partial Heimdall write. No evidence found that the complete
  image was written; no format/erase occurred.

## 7. Why recovery instead of iOS boot?
Verified facts: v68 BOOT is still installed; MISC BCB first 512 bytes are all
zero (no explicit `recovery` command); RECOVERY mapping/TWRP intact; current
recovery cmdline carries `bootmode=2` and `androidboot.odin_download=1`;
no XNU evidence survives in pstore/last_kmsg for the latest boot.

Most likely explanation: the device remained in Samsung Download/Emergency
recovery state after the failed 20 GiB Heimdall transfer, and the subsequent
boot selected the RECOVERY partition rather than BOOT. This is a bootloader
state/redirect, not evidence that XNU booted and failed. The zero BCB rules
out an explicit Android `recovery` BCB command. Because the recovery boot
overwrote the ramoops ring, we cannot prove whether XNU was ever attempted on
that boot.

## 8. Remaining uncertainties
- Exact bootloader decision and whether a hardware key combination was used
  are unobserved.
- Whether any bytes of USERDATA were written before Heimdall aborted cannot be
  proven without reading the partition (prohibited by the operator).
- Current USERDATA identity is not byte-verifiable from raw header alone;
  previous evidence indicates the pruned image was the last written volume.

## 9. Recommended next action (NOT performed)
With explicit authorization: one controlled `adb reboot` from the current TWRP,
observe the physical screen, then immediately pull pstore read-only. If it
boots iOS (Apple logo), capture the full ring and confirm whether XNU starts;
if it returns to TWRP again, treat the bootloader redirect as persistent and
plan USERDATA replacement using the previously proven TWRP `dd` path (no
Heimdall for >4 GiB), with a verified backup and explicit authorization.
Do not use Smart Switch or any restore that rewrites BOOT/RECOVERY.
