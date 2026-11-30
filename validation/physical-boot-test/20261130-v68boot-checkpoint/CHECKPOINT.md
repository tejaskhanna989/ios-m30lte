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

## Read-back verification (device back in TWRP)

- BOOT p12 first 16,314,368 bytes SHA-256 =
  `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50`
  — **exact match** to accepted v68 BOOT.
- Pstore pulled: 16,372 B, SHA-256
  `eb76da2938bc2b834b09d2e63769ec56a5de4467d7136b57b2dea41c98454ca7`,
  150 records (framing malformed after wrap; raw strings inspected).
- Raw pstore contains only framebuffer heartbeat records: `M30 FB: v=13800 …
  pr=4 copied=40435200 dirty=0` through `v=103200 … pr=4 copied=40435200`.
  No SpringBoard, SBERR, FrontBoard, lsd, M30 LS DIAG, CRASH or NSException
  records survive.
- Outcome: no native lockscreen. Accepted v68 BOOT + complete v68 USERDATA no
  longer reproduces the 8-present / 70,761,600-byte lockscreen boot; current
  boot stops at 4 presents / 40,435,200 bytes. No success claimed.
