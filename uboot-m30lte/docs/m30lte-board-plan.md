# SM-M305F `m30lte` U-Boot board plan

## Current implementation status

A source-level M30 port now exists under this directory: a buildable `m30lte_defconfig`, `exynos7904-m30lte.dts`, M30 board glue, a board-hook patch, an evidence gate and host tests. See [Documentation/M30_PORT.md](../Documentation/M30_PORT.md) for the architecture, subsystem status and hardware blockers. The plan below remains the research target list; items still UNKNOWN there have not been silently promoted to implemented values.

## Target and constraints

- Device **Samsung Galaxy M30 SM-M305F**; codename `m30lte`; **Samsung Exynos 7904 / S5E7904**; ARM64.
- Stock **Samsung S-Boot** remains in place. Secure boot remains intact. No claim that custom images are accepted.
- Required first proof: authorized **no-write RAM boot** accepted by S-Boot + secure-boot policy + verified image format + signed/shared-boot route if required + serial + recovery. Preserve S-Boot and all partitions. No flashing/erase/format/repartition/BOOT backup or BOOT/USERDATA/SYSTEM/RECOVERY changes.
- Existing active `m30lte/` (`features=<>;`) means no HakiOS XNU hardware feature is enabled; it does not prove U-Boot.

## Architecture recommendation

```text
Samsung S-Boot
  → U-Boot `m30lte` board + verified Exynos7904 drivers + verified DTB
      → shared HakiOS `cmd/hakios`, `hakios.load`, `hakios.boot`, `bootefi`
          → `arch/arm64/boot/loader.efi`
              → XNUP `kernel`,`ramdisk`,`cmdline`,`adt`,`physical`,`memsize`
                  → `mach.development.m30lte`
```

**Shared upstream code** stays in pinned scratch `uboot-m30lte/build/u-boot-m30lte-src` from U-Boot `v2026.07` commit `ece349ade2973e220f524ce59e59711cc919263f`, shared HakiOS patch + files from `references/hakios-uefi`. **M30-only code** stays in `uboot-m30lte/profiles/samsung/m30lte`, `uboot-m30lte/patches/m30lte`, `uboot-m30lte/board/samsung/m30lte`, `uboot-m30lte/configs`, `uboot-m30lte/docs`. No M30 value goes into shared `references/`.

## What existing HakiOS shared infrastructure provides

`apply.sh`, `build.sh`, `pack.py`, shared HakiOS commands + EFI USB transport + patches. `pack.py` can make Android RAM-boot image + optional HKUB + XNUP if verified loader + DTB + payload + output layout. Conditional, not proven.

## M30 board research checklist

1. SM-M305F board revision + secure boot + S-Boot version + no-write RAM-boot command + accepted Android boot image version + `kernel_addr`, `ramdisk_addr`, `tags_addr`, `dtb`, `cmdline`, page size + size limits. Do not read/write PIT/partitions.
2. Verified `m30lte` DTB + bindings + Linux vendor DTS evidence + U-Boot version + board + SoC + clocks + pins + regulators + PSCI + GIC + `CNTFRQ` + CPU + memory + reserved + cache + MMU + FDT. No invented value.
3. Exynos7904 `m30lte` upstream U-Boot target + base board + driver + Kconfig + Makefile + DRAM + `CONFIG_SYS_TEXT_BASE`, `CONFIG_SYS_LOAD_ADDR`, `CONFIG_SYS_SDRAM_BASE`, `CONFIG_SYS_MEM_SIZE`, `CONFIG_BOOTCOMMAND`, `CONFIG_EXTRA_ENV_SETTINGS`, `CONFIG_ENV_*`, `CONFIG_CMD_*`, `CONFIG_MMC`, `CONFIG_DM_*`, `CONFIG_PINCTRL`, `CONFIG_CLK`, `CONFIG_SYSRESET`, `CONFIG_WATCHDOG`, `CONFIG_SYS_WATCHDOG`, `CONFIG_SPL`, `CONFIG_SYS_CACHELINE_SIZE`, `CONFIG_NR_DRAM_BANKS`, `CONFIG_SYS_MAXARGS`, `CONFIG_SYS_CBSIZE`, `CONFIG_SYS_PBSIZE`, `CONFIG_SYS_BOOTM_LEN`, `CONFIG_SYS_UART`, `CONFIG_BAUDRATE`, `CONFIG_DISPLAY`, `CONFIG_FRAMEBUFFER`, `CONFIG_VIDEO`, `CONFIG_USB`, `CONFIG_USB_GADGET`, `CONFIG_EFI`, `CONFIG_BOOTEFI`, `CONFIG_HAKIOS`. Values remain UNKNOWN until verified; names are research targets, not defaults.
4. Verified `PAYLOAD_BASE`, reserved `hakios-payload@f0000000` or correct rebuilt payload address, `PAYLOAD_MAX_SIZE`, non-overlap with U-Boot, FDT, firmware, reserved, FB, kernel + reserved memory; no copy another phone’s address. `0xF0000000` alone is insufficient.
5. Verified `memSize`, `memSizeActual`, `memory-map`, `m30lte-corrected.adt`, `mkxnup`, `memsize`, `physical`, `cmdline`, `ramdisk`, `kernel`, `m30lte`, `m30lte`, root + `rd=`, `cpus`, `bootcpu`, `core_shift`, `machineType`, `bootFlags`, `machine`, framebuffer `v_baseAddr`,`v_display`,`v_rowBytes`,`v_width`,`v_height`,`v_depth`, cache, panel, eMMC + secure if relevant.
6. Record exact source + patch + license + toolchain + reproducible environment + checksums + hardware test results.

## Proposed build + test ladder (not claimed)

```sh
# only after verified `profile.env` + verified `m30lte_defconfig` + board support:
uboot-m30lte/scripts/build-m30lte.sh
```

1. `bash -n uboot-m30lte/scripts/build-m30lte.sh`
2. `PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/check-scaffold.py`
3. `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v`
4. Pinned U-Boot host checks + AArch64 cross-build + `u-boot.bin` + DTB + checksums.
5. Package with `references/hakios-uefi/u-boot/pack.py`, verify no overlap + image header + reservation + `mkxnup`, **RAM-boot only**, serial + framebuffer diagnostics, `hakios` + `bootefi`, with + without XNUP, repeated cold boots + recovery, separate OS verification. No flashing or partition operation.

## First concrete build/test step today

```sh
bash -n uboot-m30lte/scripts/build-m30lte.sh
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/check-scaffold.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v
```

Then run `uboot-m30lte/scripts/build-m30lte.sh`; it **currently stops** at missing verified `profile.env` and `m30lte_defconfig`. Next real step is verifying pinned upstream Exynos7904 `m30lte` support + creating verified board + defconfig + DTB; don’t fill template values speculatively.

## Release

Root `.github/workflows/uboot-m30lte-release.yml`, existing repo `tejaskhanna989/ios-m30lte`, versioned `m30lte-uboot-v*`, `SHA256SUMS`, release artifacts only after verified build + checksums + hardware + separate authorization; `M30_UBOOT_RELEASE_VERIFIED=true`. No push, commit, release, tag, flashing, or physical test.
