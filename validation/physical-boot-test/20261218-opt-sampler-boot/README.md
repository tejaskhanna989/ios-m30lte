# 2026-12-18 optimized sampler BOOT boot

- BOOT p12 e15af4ef...cca2 flashed+readback verified, rebooted 12:35:29Z.
- Screen stayed at the Apple logo (user observation).
- pstore newest record is the Darwin kernel banner; no SMP records and no
  UFS/root messages from this boot. The ring is not cleared between boots,
  so older framebuffer records are from the previous sampler boot.
- Conclusion: this boot did not reach sweet/a5xelte root device init, so the
  sampler thread was never started. Cause not yet proven; baseline v68 BOOT
  boot is the next isolation step. No lockscreen claim.
