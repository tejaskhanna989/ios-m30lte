# Legacy Exynos 7904 restoration (iOS 26.5 preserved)

**Date:** 2026-12-07
**Branch:** `reuse-experimental` (active; iOS 26.5 / XNU 12377.121.6 target home)
**Baseline HEAD:** `41785d5bfdb865344d527cb8f8cbb494c3d5f642` (clean except
pre-existing `.v55_check` submodule-dirty mode change; no physical device ops)
**Source donor:** `main` (not modified; nothing merged; nothing reset).
Main tip `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`; merge-base of `main`
and `reuse-experimental` is also `e5f4147`. Nothing was deleted going
`main` → `reuse-experimental` before this change (`git diff --name-status`
shows no `D` entries); i.e. `reuse-experimental` = `main` + iOS-26.5 work,
plus in-repo corrections, nothing lost.

## Recoverable Git references created before any replacement

- Branch: `recover/pre-legacy-exynos-restore`
- Tag: `recover/pre-legacy-exynos-restore-41785d5`
- Both point at `41785d5bfdb865344d527cb8f8cbb494c3d5f642`.
- Preserved on `origin`; `main`, `arena`, `investigation/*`, all other
  branches untouched. `main` and `arena` were not modified, merged, or reset.
- Original BOOT backup preserved (not located in repo for re-read this
  assignment; nothing written to any partition; no rollback attempted).
  Earlier recorded checksum (NOTES.md, 2026-11-18/11-19): original BOOT
  `m30-boot-original/boot.img` SHA-256
  `469c12d2d304ff4b2f07ea89ff1bc329a77f8f73037420aa260c9e68db441e78`
  (`.gitignore` lists `m30-boot-original/`, `backup/`; intent this session
  was **skip boot backup**).

## Inventory — older Exynos 7904 implementation in `main`

### Source tree (XNU patched by `xnu/patches-ios27*` + `xnu/patches-minimal*`)
- `osfmk/arm64/m30_early.c` — M30LTE early framebuffer bootstrap console +
  stubs; `#if defined(M30LTE)`; `m30_early_putc`, `m30_early_string`,
  `m30_early_mark`, `m30_early_panic`, `m30_early_disable`; M30LTE stub
  impls incl. `m30_secondary_entry`, `configure_timer_apple_regs`, cache
  clean shims; **identical in `main` and `reuse-experimental`.**
- `osfmk/arm64/proc_reg.h` — cache-line defines; `MMU_I_CLINE`, `MMU_CLINE`;
  per-board `#elif` chain (CORTEXA53/A55/A73, VMAPPLE, …); **identical
  except patches insert `#elif defined (M30LTE)`.**
- `pexpert/pexpert/arm64/board_config.h`, `pexpert/pexpert/arm64/M30LTE.h`
  (created by patch `0004`), `config/MASTER.arm64.m30lte`,
  `config/MASTER.arm64.M30LTE*` (created by patches), `makedefs/MakeInc.def`
  (`SUPPORTED_ARM64_MACHINE_CONFIGS … M30LTE`, `MACHINE_FLAGS_ARM64_M30LTE`).
- `osfmk/arm64/start.s` — common start; `SCTLR_EL1_DEFAULT` equality check
  already skipped when `!VMAPPLE`; patched `#if !VMAPPLE && !defined(M30LTE)`.

### `xnu/patches-minimal/` (shared, byte-identical on `main` + `reuse-experimental`)
- Board target + proven M30-specific patches: `0400-m30lte-board-target`,
  `0402-m30lte-board-config-header`, `0403-m30lte-hardware-overrides`,
  `9999d-m30-platform-identity`, `0085-a5xelte-board-target`,
  `0086-a5xelte-gicv2-platform`, `0099-a5xelte-architected-timer`,
  `0101-a5xelte-cpu-identity`, `0104-a5xelte-emmc-gpt-probe`,
  `0108-a5xelte-userdata-write`, `0110-a5xelte-system-bootlog`, `0404-…`,
  `0405-…`, `0408-…`, `0413-…`, `0414-…`, `0422-…` (iOS-27 line also
  carries A5XELTE/M30 diagnostic patches), plus `0004-sweet-machine-config`
  lineage. No M20LTE-specific value is blindly copied; M30-specific values
  remain evidence-tagged; `hardware_verified=0`; unresolved stays unresolved.

### `xnu/patches-ios27-rebased/` (shared + newer in `reuse-experimental`)
Shared with `main`, byte-identical: `0003`, `0004`, `0089`, `0091`, `0093`,
`0104`, `1008`, `1010`, `1012`, `1014`, `1015-m30lte-dedicated-master`,
`1016`, `1017`, `1017b`, `1018`, `1019`, `1020`, `1023`, `1024`, `9998e`.
**Older `main` contents were verified:** `main`'s `0004` contains an
accidental *duplicated* `#elif defined (M30LTE)` cache-line block and a
related `1024-m30lte-fix-proc-reg-duplicate` patch; `main`'s
`1014-m30lte-config-options-tightbeam.patch` is a **corrupt** patch
(truncated hunk `@@ -129,3 +129,12 @@` + inconsistent counts; `git apply`
rejects it). `reuse-experimental` already contains corrected, extended
restorations; those corrections were kept.

### Workflow (`main` .github/workflows/xnu-tahoe-build.yml, iOS 26.5 name/target)
Main's proven patch list (`COUNT -eq 39`; list printed and test-applied):
`patches-ios27/` {0006,0019,0020,0022,0023,0024,0025,0028,0029,0042,0048,
0049,0052,0084,0096,0099,0404,0405,0408,0413,0414,0422,9000,9998b,9999c},
`patches-ios27/9998b-m30-adt-restore`, `patches-ios27/9000-ios27-m30lte-config`,
`rebased/` {0003,0004,1008,1010,1012,1014,1016,1017,1017b,1018,1019,1020,
1021,1022}. All patch *files* referenced still exist in `reuse-experimental`
(nothing was removed), but `main`'s `1014` member cannot apply without
repair, `1021`/`1022` (PPL-disable + PPL-pmap-guards) conflict with
`reuse-experimental`'s `UCONFIG_PMAP_PPL` + `1028-m30lte-pmap-nomonitor`
initialization, `1014` contents were split into corrected `1014a/b/c`,
`9999c`/`9998b` provenance differs, and iOS-26.5 CI pipeline additions
(verifier, `set -o pipefail`, LC_BUILD_VERSION, retention) must not be
reverted. **Only the *conflicting newer Exynos* delta was removed; the
older proven components are already present (several in corrected form).**

### Non-Exynos `main` additions NOT restored (not platform implementation)
`REUSE_AUDIT*`, `BUILD_STATUS*`, `FINAL_BUILD_SUMMARY`, `PROJECT_MILESTONES`,
`BUILD_SUMMARY`, `ci.test`, `ci_test_marker`, `kexec_loader*`, `xnu_loader*`,
`fix_*.py`, `write_workflow*`, `.v55_check` (submodule; untouched),
`xnu-source*`, `site/*`. **iOS 16 source, iOS 16 SDK, iOS 16 kernel
config, iOS 16 boot artifacts in `main` are NOT restored.**

## What changed in this commit (all replacements + adapted functions)

1. **`xnu/patches-ios27-rebased/1027-exynos7904-proc-reg.patch` — DELETED.**
   This newer patch added `#elif defined(EXYNOS7904)` + `MMU_I_CLINE 6` +
   `MMU_CLINE 6` before `#else`, but `#elif defined (M30LTE)` (restored in
   `0004`, inserted earlier in the chain) already provides Exynos 7904
   cache-line defs for M30; `EXYNOS7904` activates nothing else. Keeping it
   created a duplicate/incompatible newer proc-reg initialization path.
2. **`.github/workflows/xnu-tahoe-build.yml`** — removed
   `xnu/patches-ios27-rebased/1027-exynos7904-proc-reg.patch` from
   `CORE_PATCHES`; patch count `19 → 18`. Everything else (iOS 26.5 XNU
   source pin `xnu-12377.121.6`, commit `ac9718fb…`, SDK target
   `iphoneos`, `XNU_TARGET=iphoneos`, `DARWIN_VERSION/RC_DARWIN_KERNEL_VERSION
   25.5.0`, `MACHINE_CONFIG=M30LTE`, `KERNEL_CONFIG=DEVELOPMENT`, boot/ADT
   steps, `fix_sources_all`, `LC_BUILD_VERSION platform=ios minos=26.5
   sdk=26.5`, verifier, retention) unchanged.
3. **`xnu/patches-ios27/9000-ios27-m30lte-config.patch`** — removed
   `-DEXYNOS7904` from `MACHINE_FLAGS_ARM64_M30LTE`. `-DARM64_BOARD_CONFIG_M30LTE
   -DSOC_CONFIG_m30lte -march=armv8-a+crypto -fno-ptrauth-calls
   -D__ARM64E_PTRADDR_QUARTER=0` retained; `SUPPORTED_ARM64_MACHINE_CONFIGS`
   keeps `M30LTE`; `MACHINE_FLAGS_ARM64_M30LTE` retained; all `M30LTE`
   board-config defines unchanged; `UCONFIG_SPTM/UCONFIG_EXCLAVES/
   UCONFIG_PMAP_PPL`, `NOS_ARM_PMAP`, `NOS_ARM_ASM`,
   `ARM64_BOARD_CONFIG_M30LTE`, `MASTER.arm64.M30LTE*` retained.

### Older proven Exynos 7904 implementation retained / restored, adapted for
Samsung Galaxy M30 SM-M305F (`m30lte`, Exynos 7904 / S5E7904)

- `osfmk/arm64/proc_reg.h`: `#elif defined (M30LTE)` cache lines
  `MMU_I_CLINE 6`, `MMU_CLINE 6` (64-byte; Cortex-A73 + Cortex-A53); accidental
  duplicate removed; original accidental `main` duplicate not reintroduced;
  `fix_sources_all.py` `#1` duplicate cleanup remains as safety, reports
  len==1 (nothing to remove) against the corrected `0004`.
- `osfmk/arm64/start.s`: `common_start` `SCTLR_EL1_DEFAULT` check skipped
  for `M30LTE` (`#if !VMAPPLE && !defined(M30LTE)`); M30 `m30_early.c`
  bootstrap console + `m30_secondary_entry`; `arm64` `proc_reg` restore.
- `pexpert/pexpert/arm64/board_config.h` `#ifdef ARM64_BOARD_CONFIG_M30LTE`
  block: `M30LTE`, `NO_MONITOR`, `NO_ECORE`, `ARM_ARCH_TIMER`,
  `__ARM_ARCH__ 8`, `__ARM_VMSA__ 8`, `__ARM_VFP__ 4`,
  `__ARM_COHERENT_CACHE__`, `__ARM_DEBUG__ 7`, `__ARM_ENABLE_SWAP__`,
  `__ARM_V8_CRYPTO_EXTENSIONS__`, `__ARM_PAN_AVAILABLE__`, `__ARM_16K_PG__ 0`
  (4K pages), `HAS_GIC_V3 0`, `HAS_GIC_V2 1`, `M30LTE_VTIMER_INTID 27`,
  `M30LTE_IPI_SGI 1`, `GIC_SPURIOUS_IRQ 1023`, `MAX_L2_CLINE 6`,
  `MAX_CPUS 8`, `MAX_CPU_CLUSTERS 2`, `CPMU_PMC_COUNT 10`, `CPMU_64BIT_PMCS
  0`, `MPIDR_*` compat.
- `pexpert/pexpert/arm64/M30LTE.h`: standalone board header matching
  Exynos 7904 Cortex-A73 + Cortex-A53, GICv2 (`GICD_*`, `GICR_*`, `ICC_*`;
  not GICv3; no GICv3 redistributor), `M30LTE_VTIMER_INTID 27`.
- `config/MASTER.arm64.m30lte`, `MASTER.arm64.M30LTE[.iPhoneOS]`: generic
  ARM64 selection `NOS_ARM_PMAP`, `NOS_ARM_ASM`, `ARM64_BOARD_CONFIG_M30LTE`,
  `UCONFIG_SPTM`, `UCONFIG_EXCLAVES`, `UCONFIG_PMAP_PPL`; `M30LTE` +
  `SOC_CONFIG_m30lte` machine flags.
- **GICv2** not GICv3: `arm,cortex-a15-gic`; `GICD 0x12301000`; `GICC
  0x12302000` (shim `gicr_base` slot recovered name = GICC for GICv2); sizes
  `0x1000`; shim `has_gic_v3=0`. No GICv3 sysreg diagnostic path on M30.
- **Memory:** `PHYS_BASE=RAM base`, `dram-base=0x80000000`,
  `dram-size=0x3D900000`, window end `0xbd900000`; `M30_ADT_KVA_DELTA`
  evidence-tagged UNRESOLVED; no invented reservations. (Retained; not
  changed in this commit.)
- **CPU topology:** 8 CPUs; 2 clusters; `cluster0_cpus=6` A53 little +
  `cluster1_cpus=2` A73 big; `m30lte`. Boot MPIDR `0x100`. (Evidence-tagged
  in shim `m30lte_config`, not hardware re-verified.)
- **Timer:** `ARM_ARCH_TIMER`; `vtimer_intid=27`; `CNTFRQ_EL0` value
  UNRESOLVED (`timebase=0`); `psci` enable-method recovered, not M30-verified.
- **eMMC:** `samsung,dw-mshc`, base `0x13500000`; `has_ufs=0`; not
  UFS; eMMC `GPT probe`, `multiblock` patches `0104`/`0108`; not
  hardware-verified. **Restart/power:** `restart_reason`, `restart_magic`,
  `pshold`, `machineType` UNRESOLVED (0); shim reset refuses when
  `restart_reason`/`pshold` unknown. **PSHOLD not invented.**
- **Shim + packaging + handoff** (reuse-experimental, kept intact): `shim/*`
  position-independent `m30_device()`, `m30lte_config`, `m30_payload_validate`
  (bounds/alignment/overlap/entry/ADT checks); `m30_payload_validate`;
  `m30lte_hardware_ready` rejects unresolved; `mkadt.py` authoritative ADT
  (`m30_adt_expected`, 10,180 B, SHA-256
  `2dc36c056e62a563bc5b2262c296d8731e1d8ad9e804d388054c156cec7bd577`);
  `mkpayload.py` M30LTXNU v1; `boot_args` XNU 12377 (`BOOT_LINE_LENGTH
  1024`, struct 1152, `bootFlags@1136`, `memSizeActual@1144`, seg table
  `0x448`); `deviceTreeP`, ADT PA/KVA restore (`9998b`, `9998e`);
  `m30_adt_restore`, `sweet_early_adt_readback`; `fdt.c`, `mmu.c`, `loader.c`.
- **No A30/A55/other-Samsung value is copied.** Recovered template's
  Exynos 7885 corrected to Exynos 7904. Values without actual M30 evidence
  are UNRESOLVED, not claimed hardware-confirmed. `hardware_verified=0`;
  readiness gate rejects.

## iOS 26 preservation (non-negotiable) — unchanged
- iOS **26.5** target; `M30LTE iOS 26.5 XNU Kernel Build (Tahoe 26)`.
- **XNU 12377.121.6** source pinned `xnu-12377.121.6`, commit `ac9718fb…`,
  verified tarball SHA `3898466e…`; `M30LTE` machine config intact.
- **Darwin 25.5.0**; `RC_DARWIN_KERNEL_VERSION`/`DARWIN_VERSION 25.5.0`;
  macOS 26.5 runner; no iOS 16 source/SDK/config/build restored.
- **iOS SDK + Mach-O build target**: `XNU_TARGET=iphoneos`, `SDKROOT
  iphoneos`, iPhoneOS master configs; no OSX/iOS-16 switch.
- Current **boot_args + XNU handoff**; current **ADT + payload** packaging;
  current **shim + boot packaging**; current **shim CI + kernel CI**;
  current **kernel verifier**; hard **`LC_BUILD_VERSION platform=ios
  minos=26.5 sdk=26.5`** assertion (independent re-check also passes).
- Known-good artifacts preserved: `a42c4b75…3de7a6`, `93545a9a…07a6c`
  (18,739,704 B), plus earlier artifacts; nothing overwritten; shim
  `shim/out/Image` `8d4fde07…`; `shim-boot.img`. `a42c4b…` preserved.

## Validation run locally (all PASS unless noted)
- `git diff main reuse-experimental` inventory; `git diff --name-status`
  (nothing removed); `comm` top-level; `git log main / reuse-experimental`;
  preserved `xnu-clean` pristine XNU scratch.
- **Patch application test (no XNU build possible on Linux; no macOS SDK):**
  applied final 18-patch `CORE_PATCHES` list in order to pristine `xnu-clean`
  copy; `ALL-APPLIED-CLEAN`; `fix_sources_all.py` run; `proc_reg.h` has
  **exactly one** `#elif defined (M30LTE)` Exynos block; `MMU_I_CLINE=6`;
  `MMU_CLINE=6`; **no `EXYNOS7904`.** (Compared test: `main` 39-patch list
  fails on `main`'s corrupt `1014` + `1021/1022` conflicts; `main` `0004`
  accidental duplicate verified; reuse `1014` shown corrected.)
- `python3 tools/test_exynos7904.py` **6/6**.
- `python3 tools/test_adt_consistency.py` **7/7**.
- `python3 tools/test_handoff_trace.py` **7/7**.
- `python3 tools/test_shim_packaging.py` **4/4**.
- `bash shim/build.sh /tmp/m30_payload.bin` PASS (payload validator
  malformed/truncated/overlap/bounds/ADT rejected; FDT parser; `Image`,
  `Image.sha256`, `shim-boot.img`; rejects absolute relocations; `-Werror`).
- `tools/mkadt.py` authoritative ADT output SHA `2dc36c05…`; `mkpayload`
  M30LTXNU roundtrip; `mkpayload.py` known-good kernel + authoritative ADT.
- `python3 tools/verify_m30_kernel.py --kernel …` **PASS** on
  `93545a9a…` + `a42c4b…`, checks `LC_BUILD_VERSION platform=ios
  minos=26.5.0 sdk=26.5.0`, donor-absence, GICv2-only, virtual-timer;
  independent raw parse `LC_BUILD_VERSION platform=2 (ios) minos=26.5.0
  sdk=26.5.0`. Non-Mach-O input rejected. **Not iOS 16.**
- `python3 -m py_compile`, workflow YAML `yaml.safe_load`. CI results
  (run IDs / artifacts / checksums) in *CI runs* below.
- iOS 26.5 kernel *compile* not possible on this Linux host (no Xcode +
  iPhoneOS SDK; XNU build is `macos-26` CI); kernel binary checks were run
  on the previously CI-built verified artifacts; **no physical boot.**

## CI runs / artifacts / checksums (this restoration commit `7b44048`)

**Commit SHA:** `7b4404890cb43451a8644dc700a4c12ad7c19df0`
(+ follow-up record commit; no code changes) on `reuse-experimental`.
Recoverable: `recover/pre-legacy-exynos-restore`, tag
`recover/pre-legacy-exynos-restore-41785d5` → `41785d5bfdb865344d527cb8f8cbb494c3d5f642`.

### Kernel — run `47793564001`, **success**
- Workflow `M30LTE iOS 26.5 XNU Kernel Build (Tahoe 26)`, `workflow_dispatch`,
  `reuse-experimental`, head `7b4404890cb43451a8644dc700a4c12ad7c19df0`.
- Steps green: patched-source verify; `Apply core M30LTE patch set` count
  **18**; build iOS 26.5 / Darwin 25.5.0 `M30LTE`; `Verify XNU target`;
  `Verify exact M30 kernel binary`.
- `LC_BUILD_VERSION platform=ios minos=26.5.0 sdk=26.5.0`; verifier
  `"result": "PASS"`; re-run locally on downloaded `kernel.m30lte` PASS;
  independent raw `LC_BUILD_VERSION platform=2 (ios) minos=26.5.0 sdk=26.5.0`.
- Artifact `xnu-kernel-binary-ios26.5`, id **`16049012117`**,
  `kernel.m30lte`, **18,739,704 B**, SHA-256
  **`f44519bcaddc84f7771686db2049b262bf62734975eb2666089b290888581c70`**;
  `kernel.m30lte.sha256`; inner checksum match; `expired=false`; expires
  `2027-03-07`. Additional artifacts `xnu-kernel-framework-ios26.5`
  `16049048429`, `xnu-build-tree-ios26.5` `16049735757`.
- Preserved prior kernels `a42c4b75750ccb00a202d214ead5bb483246b01f3760e6bab4350bf3953de7a6`,
  `93545a9aac2e03b2558bba9361d2bd46b1f09e2b389c80d8a45d7982adb07a6c`,
  artifacts `15995317469`, `16040835717` (`47773100137`); nothing removed.

### Shim — runs `47793536441` (push) + `47793570165` (dispatch), **success**
- Workflow `M30 shim + M30LTXNU packaging tests (no device)`, head `7b440489…`.
- Artifact `m30-shim-image`, id **`16047373147`**; `Image`, `Image.sha256`;
  SHA-256 **`726a759f85ed5f0e0db310d9aac20a70e137d15bb7ea70defa9d1bfb67e67496`**;
  `Image.sha256` value `726a759f…`; `expired=false`; `expires_at`
  `2027-03-07`. CI `bash shim/build.sh qemu`.
- Local `bash shim/build.sh /tmp/m30_payload.bin`: `Image` `8d4fde07…`;
  `Image.sha256`; `shim-boot.img` `9c073572…`; tests listed above.
- Prior shim green `47773098834`, `47763208705`, artifacts incl.
  `16047373147`; checksums in NOTES + this doc; nothing removed.

### Failures remaining
- No failed checks in CI runs `47793564001`, `47793536441`, `47793570165`
  for this commit. Non-fatal annotations (Node.js-20 deprecation; `X`-prefixed
  log lines inside successful steps; macOS capacity notice) noted. Earlier
  failed-boot pstore + recovery evidence preserved below.
- **Remaining blockers are hardware-only** (list above); no software test
  failing. Physical SM-M305F boot + XNU execution + iOS 26.5 boot **not
  claimed**; physical rollback + original BOOT checksum readback + hardware
  values unresolved pending read-only evidence + controlled attempt (NOT
  authorized/performed in this assignment).

## Failed-boot pstore + recovery evidence (preserved; nothing overwritten)
This assignment does not authorize physical device operations. Failed-boot
evidence from the earlier authorized flash+test boot (device `m30lte`;
test image `shim-out/shim-boot.img` sha256 `9c0735725c0bc20fb9965f1c653098c846bf23a20b20efc102cd4cc932d72624`
from prior session; attempt not repeated; result **boot loop → recovery**;
no rollback performed in the no-physical-ops scope; `USERDATA`, `SYSTEM`,
`RECOVERY`, `BOOT` writes bounded to that earlier single `BOOT` test flash;
**for THIS assignment no writes/reboots were performed**).

- `validation/bootlog/bootlog-20261207T085510Z.jsonl`
  sha256 `b3bf89f549f0c9f132e0f2ddb0e9e770e3f480cd9a3f94d3ee23a724bc8f0a8b`
  (27 records; timestamped append-only; sha checked unchanged)
- `validation/bootlog/bootlog-20261207T085530Z.jsonl`
  sha256 `3832fcaf9f2820de7f9c53b778b7bdc21fc3e2aeb571de6d0d8a27e818c18e23`
- `validation/bootlog/pmsg-20261207T085510Z.bin`
  sha256 `3da452cbd9bcb7ebe76e819feda1aacc15434764a56024e7ca5d9b66ae6ed4eb`
  (pulled `/sys/fs/pstore/pmsg-ramoops-0`, read-only; raw preserved;
  identical copy also in second capture `pmsg-20261207T085530Z.bin`)
- `validation/bootlog/pmsg-20261207T085530Z.bin`
  sha256 `3da452cbd9bcb7ebe76e819feda1aacc15434764a56024e7ca5d9b66ae6ed4eb`
- `pstore_logs/pmsg-ramoops-0` sha256 `3079f3660f89fb353b66bbe4a5f809da068aa6c78757b305d0bd0f99bf12d64f`
  (pre-existing; unmodified)
- Merged/exported view `/tmp/boot_20261207.txt` (54 records; outside repo;
  raw files in repo preserved). Latest pstore snapshot in-repo checksums
  above are after capture; no tool run in this assignment modified them.
- Recovery state observed read-only earlier: device in **recovery**;
  `/cache/recovery/` contains `intent`, `last_log.gz`, `log.gz`,
  `recovery.fstab`, `storage.fstab`, `.version`; `/sys/class/recovery/state`
  absent. Recovery logs were **not** pulled in this assignment (no physical
  device operations). Nothing in `recovery/`, `dtb/`, `backup/` (git-ignored
  device dumps) was created/modified.
- Failed-boot findings recorded (no XNU markers observed; pstore content
  contains recovery/adbd records; framebuffer not decodable; **no claim of
  XNU execution**; boot loop reported; strongest evidence = image flashed +
  boot loop + recovery state + pstore recovered, NOT iOS boot).
- User-supplied custom pstore capture watcher + decode tooling
  (`tools/m30_bootlog.py`, patch `0406`, pstore workflows documented in
  `docs/M30_BOOT_PACKAGE.md`, credited as **the user's invention**) used
  unchanged; raw + timestamps preserved.
- Existing `pstore_logs`, `validation/`, `m30-patch-evidence/`,
  `m30-kernel-identity/`, `docs/M30_BOOT_PACKAGE.md`, `NOTES.md` history
  preserved; nothing under them was rewritten.

## Remaining hardware blockers (require physical SM-M305F observations;
not invented; readiness gate rejects `hardware_verified=0` + UNRESOLVED)
- Samsung ABL/S-Boot incoming `x0–x3`, exception level at shim entry,
  MMU/cache state, actual incoming `x0` (DTB vs other), `x1`, `x2`, `x3`.
- Real Samsung DTB address + format; whether boot-image DTB or ABL DTB is
  passed; `/chosen linux,initrd-*` presence + width; real boot-image vs ABL
  handoff; **actual shim load address** (boot.img header says `0x10008000`;
  historic evidence shows `0x80080000` execution; unresolved); entry offset.
- Memory reservations; real DRAM banks; whether `dram-size=0x3D900000`
  vs first bank `0x3DA00000`; reserved regions; secure/tee carveouts;
  `M30_ADT_KVA_DELTA`; ADT PA/KVA restore correctness on hardware; ADT
  `deviceTreeP` mapping verification on device; `M30_ADT_PHYS_LIMIT`.
- `restart_reason`; `restart_magic`; `pshold`; Samsung restart/PSHOLD
  contract; `machineType`; `reset_prepare`/`reset_complete`; reboot reason
  scratch register values (not invented; patch `0402` ALIVE `0x11cb0000`
  is not restart evidence).
- `CNTFRQ_EL0` timer frequency (timebase `0`; not claimed 24000000 verified;
  26 MHz from M20 donor NOT copied); `CNTPCT`/`CNTV`; vtimer INTID verified
  on hardware; `ptimer_intid`; `sgi_intid`.
- PSCI version/calls on M30 (`psci_version`, `psci_cpu_on/off/suspend`,
  `psci_system_reset`, `psci_features` recovered `0x8400000x`/`0xc400000x`
  NOT verified on M30); PSCI cpu on/off/suspend; `psci_cpu_on_id`;
  `enable-method`; secondary CPU init on real clusters; `m30_secondary_entry`.
- GICv2 observed bases/sizes + INTIDs on M30 hardware (`GICD 0x12301000`,
  `GICC 0x12302000`, `vtimer=27`, `IPI=1`, `ptimer` recovered NOT
  hardware-verified; M20 GIC-400 note; `GICC` vs `GICR` naming for GICv2
  resolved in shim but hardware not re-verified); interrupt controller
  behaviour; IRQ/FIQ routing; priorities; `GIC_SPURIOUS_IRQ`.
- Framebuffer geometry/address/format + DECON trigger on hardware
  (`fb_phys=0xEC000000`, `fb_w=1080`, `fb_h=2340`, `fb_stride=4320`,
  `fb_size`, `fb_depth`; `m30_early.c` uses in-window splash `0x9c000000`;
  DECON `0x14860000` in donor; pmsg `0x92400000`/`0x92404000` recovered;
  `s3cfb.bootloaderfb=0xec000000` from Android `/proc/cmdline` read-only
  observation but NOT proven XNU-safe); console strategy; pstore mirror
  address + size on hardware; `iso_font`.
- eMMC base/size verified on hardware; eMMC bus config; samsung dw-mshc
  contract; eMMC partition map `BOOT` (`/dev/block/mmcblk0p12`, 33,554,432 B
  recovered) + `USERDATA` target; eMMC read/write probe results on M30;
  root `md0`/UFS vs eMMC root; `samsung_dw_mshc`.
- Samsung boot contract details for Odin/Heimdall BOOT v2 image acceptance;
  ABL accepting shim `mkbootimg` v2 `base 0x80000000`, `kernel_offset
  0x80000`, `ramdisk_offset`, `tags_offset`, `page_size`, `dtb`, `os_version`
  fields; Odin S-Boot accepting test image vs stock BOOT; rollback to
  original BOOT verified readback; original BOOT checksum re-verified.
- `UCONFIG_SPTM/UCONFIG_EXCLAVES/UCONFIG_PMAP_PPL` monitor-less assumptions
  on hardware; `NO_MONITOR`; `NO_ECORE`; `M30LTE` secure-monitor contract;
  `SOC_CONFIG_m30lte` hardware features; CPU `MIDR`/`MPIDR`; `mpidr`
  affinity mapping `0x100` + `0x0/1` + `0x200/201 + 0x100-103` (recovered
  M20-style topology for M30 not hardware-verified); `nr_cpus=8` verified;
  cluster sizes verified.
- **Physical boot itself.** Kernel CI + shim CI are *software* validation
  only. Physical boot remains unverified; XNU execution on hardware not
  claimed; no iOS boot claimed; no user data preservation verification
  beyond not touching USERDATA; no device ops performed for this assignment.

## Scope honesty
No `main`/`arena`/other-branch modifications. No resets/merges. No physical
device operations, flashing, rebooting, partition writes, bootloader
changes, repartitioning, unlocking, factory reset, `USERDATA`, `SYSTEM`,
`RECOVERY`, `BOOT` (for THIS assignment; no physical ops). No invented
hardware values; nothing copied from A30/A55/M20; no iOS-16 restoration;
**iOS 26.5 / XNU 12377.121.6 / Darwin 25.5.0 target intact; physical boot
NOT claimed.**
