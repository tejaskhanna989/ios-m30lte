# 2026-12-18 sampler BOOT-only physical boot

- Device: SM-M305F / m30lte, bootloader M305FDDU8CVK1, TWRP identity gate PASS.
- BOOT p12 written with `ios-boot-sampler.img`
  sha256 `31057fb99750be0b33553e8b2778dad171dbc8929d278d4168a59597254bb9a5`
  (kernel run 50240072732, kernel sha256 `ba563b25...65151d`), readback
  prefix verified, previous BOOT backed up (`652848ec...dda69`).
- Rebooted 2026-12-18T08:03:50Z; pulled pstore at 08:18 after returning to TWRP.
- Result: NO `SMP` records survived in the 16 KiB pmsg ring (150 records,
  clean=False). The ring holds late framebuffer/backboardd setup ending at
  `SWEET FB: display on`. Reason is not yet proven; two candidate causes:
  (a) sampler lines exceeded the mirror's 231-byte record limit
  (m30_pmsg_emit drops them), (b) ring wrap by later console output.
  No lockscreen claim is made from this capture.
- Next BOOT (commit 5b2991d) caps sampler lines at 228 bytes with a
  per-process budget and prints `SMP --- sampler start` so presence is
  decidable from the next capture.
