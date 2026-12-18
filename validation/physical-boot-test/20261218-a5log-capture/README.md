# 2026-12-18 durable a5log capture (BOOT 578e5279...)

- BOOT p12 `578e527931b72913353fb70533f54d852d07f8c81459cb7739a6aa11f5f9af74`
  with `a5log=1`, flashed and readback-verified; booted 15:41:24Z.
- The 4 MiB log in the USERDATA tail (LBA 122124287) held 72,140 bytes,
  seq 46: `A5XELTE LOG: log at LBA ...`, `SMP --- sampler thread start 0`,
  `SMP --- sampler start names=lsd,SpringBoard,backboardd budget=400`.
- No `SMP --- sample` line: the console log stops around 9 minutes in,
  before the first 10-minute sample. The retained tail shows lsd[100]
  repeatedly denied the CPU-monitor escape and daemons still starting.
- Conclusion: the durable capture works; the sample delay was too long.
  Next BOOT samples from 60 s every 30 s (40 samples) with a 2000-byte
  per-process budget.
