# Complete original v68 USERDATA restoration — PASS (2026-11-29)

Authorized no-backup USERDATA-only restoration executed with the TWRP dd
method. No Heimdall, no Fastboot, no other partition touched, no reboot issued.

Source: `/home/tejas/Downloads/complete-userdata/ios-root-20H392.img`
- size 21,474,836,480 bytes
- SHA-256 `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5`

Preconditions: device m30lte / M305FDDU8CVK1 / 320081735bb166a3 in recovery;
USERDATA -> mmcblk0p28, 57,038,340,096 bytes; BOOT p12 prefix
`629843b5...8c50` = accepted v68.

Write: `dd of=/dev/block/by-name/USERDATA bs=4M` — 82319+0 records in/out,
21,474,836,480 bytes copied in 822.916 s (24.9 MB/s), completed 10:45:59Z.

Post-write verification:
- full 21,474,836,480-byte readback SHA-256 =
  `5f2e2aa6...699b5` — EXACT MATCH to source
- HFSX signature at offset 1024 = `5848 0500` ("HX", version 5)
- fsck.hfsplus unavailable in recovery; integrity established by full
  readback hash + HFSX signature (and CI fsck "iOSRoot appears to be OK")
- BOOT p12 prefix unchanged = `629843b5...8c50`
- VERIFICATION PASS at 11:07:35Z; device left in recovery, no reboot.

The complete, unmodified original iOS 16.7.16 / 20H392 userspace is now on
USERDATA. Awaiting operator instruction for any boot attempt.
