# v102 — controlled v68 + pristine USERDATA reproduction: FAILED

Authorized physical execution. Result: **no native lockscreen**. User reported
"Apple logo only" at ~10 minutes after boot. No patch was flashed; BOOT was
already the accepted v68 and was not rewritten.

## Verification and execution timeline (UTC)

- 14:56:45Z identity PASS: `m30lte`, `M305FDDU8CVK1`, serial `320081735bb166a3`.
- Partitions: USERDATA p28 (57,038,340,096 B), BOOT p12 (33,554,432 B),
  SYSTEM p20, RECOVERY p13. BOOT pre-hash = `629843b5...8c50` (already accepted v68).
- 14:56:45Z–15:24:25Z current USERDATA prefix backed up (21,474,836,480 B),
  gzip 5.6 GB, decompressed SHA-256 `e167180ec8a7fd6db1c0c1d8419d91a806cbc9869870fe26c0bbdf62a71be5f3`,
  gzip integrity PASS.
- 15:32:49Z–15:46:16Z pristine image restored to USERDATA p28 only:
  21,474,836,480 B copied (806.97 s).
- 15:47:02Z–16:10:07Z readback verification: full SHA-256
  `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5` — EXACT MATCH;
  HFSX signature `HX` v5; BOOT unchanged `629843b5...8c50`. No other partition written.
- 16:10:37Z single boot issued (`adb reboot`). Visual check at ~10 min:
  **Apple logo only, no lockscreen**.
- Device returned to recovery; pstore pulled read-only, 16,372 B, SHA-256
  `076d7f125594c061f607b4713f94aa722e607e523a7401ef5f98a04f9cc950ca`.
  Identity rechecked in recovery: `m30lte` / `M305FDDU8CVK1`.

## Pstore result

Framebuffer heartbeats stop at `M30 FB: v=16200 sw=5 pr=4 copied=40435200
skip=12`, identical to the previous failed checkpoint. The accepted successful
boot reached `sw=11 pr=8 copied=70761600` and showed a stable lockscreen.
Records also show `M30 UI: sb=27 bb=57` (SpringBoard/backboardd launched),
`CRASH identityservices`, `CRASH iconservicesagen`, and IRT patch records with
`csblk≈4086 csfail=8 csvok≈37853`.

## Conclusion

Restoring the byte-exact original USERDATA image with the byte-exact accepted
v68 BOOT did **not** reproduce the lockscreen. The hypothesis that mutated
USERDATA alone caused the regression is therefore not supported. The first-boot
marker storage remains unidentified and is not assumed responsible.

## Next evidence-supported action (no physical write)

Compare the kernel diagnostic divergence between the accepted boot and this one:
the `sw`/`pr` presentation progression (stops at sw=5/pr=4 vs sw=11/pr=8) and
the IRT/code-signature counters. Both boots used identical BOOT and USERDATA
images, so any remaining difference is outside those two images. No kernel
patch is justified; keep the verified backup and pristine image intact.

## Rollback state

Device is in recovery. Current USERDATA is the pristine image as written, now
mutated by the failed boot. Backup of the pre-restore state is preserved as
above; original BOOT backup `469c12d2...441e78` remains intact. No SYSTEM or
RECOVERY write occurred.
