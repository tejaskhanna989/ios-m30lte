# 2026-12-19 maxmem A/B (BOOT-only, equal sampler window samples 0..5)

Artifacts:
- maxmem=1024 BOOT `59be573a...` (CI 50486798899), kernel cache hit `0d7d42ee...`
- maxmem=292 control = pre-experiment BOOT `b7d1ead7...` restored, readback exact

Measured (same sampler config, 10 s interval, equal window):
| metric | maxmem=1024 | maxmem=292 |
|---|---|---|
| vm_page_bootstrap free pages | 238,999 (~934 MiB) | 64,337 (~251 MiB) |
| compressor | 985M | 292M |
| crashes <= sample 5 | 7 (driverkitd, backboardd, logd_helper, installcoordinationd x3, duetexpertd) | 1 (driverkitd) |
| lsd t0 distinct pcs | 4 / 5 samples | 4 / 5 samples |
| SpringBoard t0 distinct pcs | 3 / 6 samples | 4 / 6 samples |

Result: maxmem=1024 is applied and removes the memory ceiling, but does not
increase lsd operation throughput and adds early crashes including
backboardd SIGBUS. Not a success; the 292 MB BOOT was restored.
