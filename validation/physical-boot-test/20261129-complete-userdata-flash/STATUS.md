# Complete original USERDATA flash attempt — STOPPED (2026-11-29)

Authorization was for USERDATA only, via Samsung Download Mode + Heimdall,
no readback, no reboot until verification, no other partition writes.

Verification passed before any write:
- published manifest OK; all 4 release parts OK
- reconstructed image exactly 21,474,836,480 bytes
- full SHA-256 5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5
- device m30lte / M305FDDU8CVK1 / 320081735bb166a3, in recovery
- USERDATA /dev/block/mmcblk0p28, 57,038,340,096 bytes; image fits
- original BOOT backup 469c12d2...441e78 intact

Write attempt: `heimdall flash --USERDATA <20 GiB image> --no-reboot`
failed at 0% with:
  ERROR: Failed to confirm end of file transfer sequence!
  ERROR: USERDATA upload failed!
  ERROR: Failed to send end session packet!

No write verification was possible. No PIT verification was performed.
No reboot was issued by the harness. Device is still in Download Mode
(heimdall detect succeeds; ADB unavailable). STOP — no further action taken.

run.log preserves the full attempt.
