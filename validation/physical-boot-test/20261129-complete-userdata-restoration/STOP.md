# STOP — complete USERDATA restoration not performed (2026-11-29)

Authorization was for USERDATA p28 only, using the TWRP dd method, with a
verified backup strategy required before writing.

## Preconditions verified (all read-only)
- Source image exists: `/home/tejas/Downloads/complete-userdata/ios-root-20H392.img`
  size 21,474,836,480 bytes, SHA-256
  `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5`
  (re-hashed in this session).
- The 4 reconstructed gzip parts are NOT present (operator deleted them); they
  cannot be re-verified locally. The CI release/assets remain the provenance.
- Device: Samsung Galaxy M30 / `m30lte` / bootloader `M305FDDU8CVK1`, serial
  matches, ADB state = `recovery` (TWRP/OrangeFox), not booting XNU.
- Target: `/dev/block/by-name/USERDATA` -> `/dev/block/mmcblk0p28`,
  capacity 57,038,340,096 bytes. Image fits.
- BOOT p12 prefix (7,966 sectors) SHA-256 =
  `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50`,
  exact match to accepted v68 BOOT.

## STOP reason — no safe backup
- Laptop free space: 15 GB on `/` (116 GB total, 96 GB used). A full backup of
  the 57,038,340,096-byte USERDATA cannot be stored locally.
- No external/removable storage is mounted on the laptop (only root and /boot;
  tmpfs 2.3 GB). No USB/SD card device is available.
- Device-side: no `/sdcard`/external storage mount; only /cache (126 MB free),
  /dev, /mnt, /tmp tmpfs. Writing a backup there would either fail or write
  into the very partition being replaced.
- No authorized remote storage destination exists.

Per instruction ("If a safe backup cannot be made, STOP and report"), no write
was attempted. No partition was flashed, formatted, erased, or rebooted.
BOOT backup `469c12d2…441e78` untouched. The source image remains intact for
a future authorized attempt once adequate backup storage is provided.
