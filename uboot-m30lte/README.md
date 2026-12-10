# M30LTE U-Boot port scaffold

**Target:** Samsung Galaxy M30 SM-M305F, codename `m30lte`, Samsung Exynos 7904 / S5E7904, ARM64.  
**Bootloader being preserved:** Samsung **S-Boot**. No claim is made that S-Boot can RAM-boot, accepts unsigned images, bypasses secure boot, or can start this port.  
**Status:** **scaffold only; not buildable as an M30 image; no hardware value is verified; no physical operation or release has occurred.**

## Location

This directory is `uboot-m30lte/` at repository root. It does **not** contain a new repository, vendor copy, or donor board. Generic upstream U-Boot and shared HakiOS U-Boot/UEFI infrastructure remain separate:

```text
uboot-m30lte/shared/u-boot/    attributed pinned HakiOS U-Boot patches + scripts (read-only integrated copy)
uboot-m30lte/shared/           attributed HakiOS UEFI packaging + porting guide (read-only integrated copy)
arch/, kernel/, tools/, workbench/
                        active HakiOS loader, XNU patch packaging, XNUP and tests
xnu/                    active XNU source + verified kernel artifact
xnu-deps/               active XNU build dependencies
m30lte/                 active `m30lte` HakiOS loader board package
kernel-patches/         active standalone Qualcomm-free / QEMU patch set
```

Reusable shared infrastructure integrated at `uboot-m30lte/shared/` from pinned `references/hakios-uefi`:

- pinned U-Boot tag `v2026.07`, commit `ece349ade2973e220f524ce59e59711cc919263f`;
- `u-boot/build.sh`, `u-boot/apply.sh`, `u-boot/pack.py`;
- shared `patches/hakios.patch`, `files/`, `cmd/hakios`, `hakios.load`, `hakios.boot`, `bootefi`;
- `CMD_HAKIOS`, `CMD_BOOTEFI`, `EFI_HAKIOS_USB_DEVICE`, `EFI_LOADER`, `PSCI` requirements;
- optional `mkxnup` + `mkboot` output for XNUP `kernel`, `ramdisk`, `cmdline`, `adt`, `physical`, `memsize`, if a verified `mach.development.m30lte` + real M30 ADT + `memSize` are later supplied;
- `docs/porting-a-board.md`, including verified RAM-boot, secure-boot, DTB, DRAM reservation, `PAYLOAD_BASE=0xF0000000`, payload reservation `hakios-payload@f0000000`, `PAYLOAD_MAX_SIZE=64 MiB`, serial + recovery testing. **No M30 value for those requirements has been established.**

## M30-specific contents

```text
uboot-m30lte/profiles/samsung/m30lte/        M30 profile template + overlay destination
uboot-m30lte/configs/                        defconfig templates; no verified `m30lte_defconfig`
uboot-m30lte/patches/                        M30-specific patches; none invented
uboot-m30lte/docs/                           integration + verification plan
uboot-m30lte/scripts/build-m30lte.sh         fail-closed build wrapper around shared HakiOS U-Boot
uboot-m30lte/scripts/check-scaffold.py      read-only scaffold checks
uboot-m30lte/tests/                          scaffold tests
```

## Required before a real build

1. Verify Samsung S-Boot has an authorized **no-write RAM-boot** command + image format + secure-boot policy. Preserve S-Boot; do not flash any partition.
2. Verify SM-M305F board revision + exact DTB source + bindings; don’t copy a donor DTB or guess registers. Inspect verified vendor source only as evidence, not as automatic U-Boot reuse.
3. Identify correct U-Boot base board / SoC family. Source-corroborated Exynos7904 + CPU information does **not** prove U-Boot Exynos7904 M30 support. Don’t invent `CONFIG_ARCH_*`, `CONFIG_TARGET_*`, driver names, clocks, pins, regulators, addresses, `BOARD_*`, `CONFIG_SYS_*`, `CONFIG_SPL_*`, DRAM training, USB, FDT, framebuffer, eMMC, PSCI, GIC, CNTFRQ, or memory-map values.
4. Add verified `profiles/samsung/m30lte/profile.env`, `u-boot/files/configs/m30lte_defconfig`, board C/Kconfig/Makefile, `dts`, `drivers`, and patches in this directory. Keep generated checkouts + artifacts under `uboot-m30lte/build/`, out of shared `references/`.
5. Build to produce `uboot-m30lte/build/release/u-boot-m30lte.bin`; test U-Boot host checks + AArch64 build + serial boot + memory map + `hakios` + EFI + XNUP handoff in stages. Reaching a logo is not OS boot.

## Build

```sh
uboot-m30lte/scripts/build-m30lte.sh
```

Currently exits **nonzero before cloning or copying** because verified `profile.env`, `m30lte_defconfig`, and verified board configuration are absent. `UBOOT_DEFCONFIG=m30lte_defconfig` in `profile.env.template` is **not evidence**.

## Release automation

`.github/workflows/uboot-m30lte-release.yml` (repository-root workflow, required by GitHub Actions; outputs stay under `uboot-m30lte/`) contains reproducible, fail-closed **GitHub Releases** automation for the existing `tejaskhanna989/ios-m30lte` repository. It requires a verified build; generates `SHA256SUMS`; attaches release artifacts + checksums to versioned `m30lte-uboot-v*` tag releases; runs no physical commands. **It has not run, no tag/release exists, no artifact is claimed verified, and no commit or push was performed.** Releases must not be published until build + artifacts + checksums + hardware results are verified and separately authorized.

## Prohibitions

No flashing, erase, format, repartition, BOOT/USERDATA/SYSTEM/RECOVERY modification, partition reads/writes, BOOT backup, physical operation, secure-boot bypass, or pushes. No hardware value is promoted to verified.
