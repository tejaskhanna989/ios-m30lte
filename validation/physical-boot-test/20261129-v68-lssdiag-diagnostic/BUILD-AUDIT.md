# v68 lockscreen diagnostic BOOT — build audit and flash handoff

READ-ONLY build audit. Physical actions follow only after explicit approval
(now granted for BOOT-only flash and reboot).

## Source and baseline
- Exact v68 source commit `18322e15` (167 patches).
- Only two added patches, both re-authored against the v68-era buildtree:
  - `0455-m30-lockscreen-diag.patch`, SHA-256 `da8bccebe22d804fb2f4b72a60e88277794f2218e36dc669e3209d1a8c56e00d`
  - `0456-m30-uihb-ring-budget.patch`, SHA-256 `a3a54189a22137b78cf1ac1b06c0c7827e171c5fe9ec39aeaf2505a4b3af3886`
- Boot arg `m30sblockdiag=1` added to the payload cmdline; no other cmdline change.
- USERDATA unchanged: complete original v68 image `5f2e2aa6…699b5`.

## Diagnostic behavior (bounded, read-only)
- 0455: default-off; samples `SpringBoard,backboardd` into durable pmsg;
  first sample 45 s after launchd start, then 60 s intervals, max 6 samples;
  stack buffers only; no UI/daemon/security injection.
- 0456: default sampler set dormant (`-`); hard byte budget
  `m30samplebudget` KiB (default 2) with truncation marker; no allocation.
- No changes to AMFI, code signing, framebuffer, boot flow or userspace.

## CI
- Kernel build: run `46272961978`, workflow `xnu.yml` (`397987300`), branch
  `arena/v68lssdiag`, commit `ace0dcbb`, **GREEN**.
  - kernel SHA-256 `655d15cec3aeb419afed81392bbb055378852a318bb51fd32850a7201f41e7b0`, 16,824,160 B
  - both 0455/0456 recorded `applied` in `m30-patch-manifest.tsv`;
    provenance result PASS.
- BOOT packaging: run `46274562582`, workflow `diag-boot-candidate.yml`
  (`434695635`), **GREEN**.
  - payload SHA-256 `058993f8433d95f955722608c3c677e73db1f9a26db129b4ed8e42cc660a1c6a`
  - combined SHA-256 `5ed9efcff84d4ef8cfe0eb4a9a3f766965ac377d31e53f770f198ddd11006d07`
  - **BOOT image `ios-boot.img` SHA-256 `2f3d3eba73042a1a63fa4a44032e9a8048537ec815d6471577d2a807850b3b91`**
  - release `diag-v68-lssdiag-46274562582`

Note: the packaging workflow's JSON `diagnostic_*_applied` flags are false
because it parsed build.log text against TSV manifest format; the authoritative
kernel artifact `m30-patch-manifest.tsv` shows both patches applied. No
patch-content issue.

## Flash handoff (authorized)
- Device: Galaxy M30 SM-M305F / `m30lte`, bootloader `M305FDDU8CVK1`.
- Target: BOOT p12 only (33,554,432 B). USERDATA p28, SYSTEM p20,
  RECOVERY p13 untouched. No Fastboot. Original BOOT backup
  `469c12d2d304ff4b2f07ea89ff1bc329a77f8f73037420aa260c9e68db441e78` preserved.
- Command (after hash/identity recheck):
  `heimdall flash --BOOT /tmp/opencode/diagboot/ios-boot.img --no-reboot`
- Then one controlled reboot; observe screen; pull pstore read-only after
  returning to TWRP.

## Physical execution (authorized)
- Pre-write gates PASS: candidate SHA `2f3d3eba…b3b91`, 16,313,120 B;
  device `m30lte` / `M305FDDU8CVK1` / serial; BOOT p12 33,554,432 B;
  original BOOT backup `469c12d2…441e78` intact.
- `heimdall flash --BOOT ... --no-reboot`: **BOOT upload successful** at 14:47:50Z.
- `heimdall print-pit --resume`: reboot issued at 14:47:55Z (single controlled boot).
- No other partition written; USERDATA p28 unchanged.
