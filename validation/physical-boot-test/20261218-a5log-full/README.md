# 2026-12-18 full 40-sample capture (BOOT a7ef7a17...)

- BOOT p12 `a7ef7a170f83b60db4d806a8b7434c34f1090cc29daa9ff5e0ccfee43c2e5da0`
  with `a5log=1`, flashed and readback-verified, booted 18:37:06Z.
- Durable log in the USERDATA tail: A5XLOG1 seq 258, 261,262 bytes, 42
  sample markers = start + samples 0..39 (30 s apart).
- sampler_timeline: SpringBoard t0 has 2 distinct pcs in 40 samples; the
  same 3-frame chain repeats in 39 of them (permanent LS context wait).
  lsd threads show 4-28 distinct chains each, heavily repeated.
- Addresses resolved in the 20H392 symbolication CI run.
