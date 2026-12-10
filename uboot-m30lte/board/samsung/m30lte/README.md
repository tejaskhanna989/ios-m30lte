# Samsung `m30lte` board integration

**Samsung Galaxy M30 SM-M305F / `m30lte` / Exynos7904 (S5E7904), ARM64.** Samsung S-Boot remains the stock bootloader; no RAM-boot or secure-boot exception is asserted.

No `m30lte.c`, `Kconfig`, `Makefile`, DTS, board driver, `CONFIG_TARGET_M30LTE`, `CONFIG_ARCH_*`, memory map, `BOARD_*`, `CONFIG_SYS_*`, `CONFIG_SPL_*`, DRAM training, FDT, GIC, PSCI, CNTFRQ, CPU, clock, pin, regulator, framebuffer, eMMC, or secure value has been invented.

## Actual shared apply destination

Shared `references/hakios-uefi/u-boot/apply.sh samsung/m30lte`, when called by `uboot-m30lte/scripts/build-m30lte.sh` with `HAKIOS_PROFILE_ROOT=uboot-m30lte/profiles`, copies:

```text
uboot-m30lte/profiles/samsung/m30lte/u-boot/files/
```

into scratch pinned U-Boot `uboot-m30lte/build/u-boot-m30lte-src/`, **not** `references/`. `apply.sh` first applies shared HakiOS patch; M30 patches in `uboot-m30lte/patches/m30lte/`, if any, need separately recorded application.

## Evidence sources checked

- current `new-m30/m30lte` HakiOS loader board `m30lte`, `soc=s5e7904`, `features=<>;`
- current `mach.development.m30lte` source + verified kernel artifact baseline, not physical proof
- `new-m30/m30lte/PROVENANCE.md`, `HARDWARE.md`, `docs/BOOT_PROCESS.md`, `docs/ROADMAP.md`
- historical read-only `old-main` XNU-8796 M30 + physical evidence + conflicts, not automatic XNU12377 truth
- exact-model vendor kernel repo `akhil1999/android_kernel_samsung_m30lte`, revision `095206579f69121278ed1dd5fd0d7975c0705c6a`, source-level only
- `references/hakios-uefi`, `origin/u-boot` in `references/hakios-sm7325` (Qualcomm SM7325, **not** M30 donor proof)

## Verified vs unknown

VERIFIED: target model/codename/SoC from project + vendor source; GICv2 + eMMC + FB + CPU + timer clues are only **source-corroborated / historical / donor / unknown** until checked on exact SM-M305F. UNVERIFIED: U-Boot upstream M30 target + verified defconfig + secure-boot no-write. UNKNOWN: physical hardware + incoming + memory + root details. No physical operation.
