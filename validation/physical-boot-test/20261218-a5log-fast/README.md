# 2026-12-18 fast sampler capture from the durable a5 log

- BOOT `797ab463...a6334` (a5log=1) flashed and readback-verified, booted 16:24:23Z.
- Pulled read-only from the USERDATA tail (A5XLOG1, seq 41, 101,551 bytes).
- 14 complete samples (60 s first, then every 30 s) captured before console
  logging stopped; each line is `SMP <proc> tN pc ... lr ... bt ...`.
- sampler_timeline.py: SpringBoard t0 holds one kernel pc for 12 samples
  (STUCK), lsd threads move between calls, several backboardd threads show
  repeated chains. Addresses are unresolved here; symbolicated in CI with
  the matching 20H392 dyld cache.
