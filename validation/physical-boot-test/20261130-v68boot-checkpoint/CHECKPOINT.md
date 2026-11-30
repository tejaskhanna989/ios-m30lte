# Checkpoint — operator flash of accepted v68 BOOT (2026-11-30)

Operator report: manually flashed the accepted v68 BOOT at **13:28 IST**
(07:58 UTC) and resumed the device. This checkpoint records that event as the
current physical state; no harness write was performed for this checkpoint.

Intended artifact (verified on host):
- `validation/ios-candidate-v68-out/ios-boot.img`
- SHA-256 `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50`
- size 16,314,368 bytes; BOOT target p12, 33,554,432 B.

Host SHA recheck at checkpoint time:
629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50  validation/ios-candidate-v68-out/ios-boot.img

Device state at checkpoint creation:
- ADB: no device visible.
- Heimdall: no compatible Download Mode device detected.
- Therefore the installed BOOT hash was **not** read back in this session;
  confirmation is pending device reconnection in TWRP/recovery.

Safety:
- No harness flash/reboot for this checkpoint.
- USERDATA p28 remains the complete restored v68 image
  `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5`.
- SYSTEM p20 and RECOVERY p13 untouched.
- Original BOOT backup `469c12d2d304ff4b2f07ea89ff1bc329a77f8f73037420aa260c9e68db441e78` intact.

Next: when the device reconnects in recovery, read BOOT p12 prefix and compare
to the v68 hash; observe/preserve pstore if a boot was attempted.
