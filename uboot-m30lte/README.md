# M30LTE U-Boot port

**Target:** Samsung Galaxy M30 SM-M305F, codename `m30lte`, Samsung Exynos 7904 / S5E7904, ARM64.  
**Bootloader being preserved:** Samsung **S-Boot**. No claim is made that S-Boot can RAM-boot, accepts unsigned images, bypasses secure boot, or can start this port.  
**Status:** **source-level implementation; AArch64-buildable; no hardware value is verified; no physical operation or release has occurred.** A successful build is not a bootable or flashable M30 image.

## Architecture and current implementation

See [Documentation/M30_PORT.md](Documentation/M30_PORT.md) for the full architecture, subsystem status, blockers and validation levels. Supporting investigations:

- [Documentation/BOOT_CHAIN_INVESTIGATION.md](Documentation/BOOT_CHAIN_INVESTIGATION.md) — S-Boot handoff findings.
- [Documentation/EXYNOS7904_UPSTREAM_AUDIT.md](Documentation/EXYNOS7904_UPSTREAM_AUDIT.md) — upstream subsystem audit.
- [Documentation/M30_EVIDENCE_MANIFEST.md](Documentation/M30_EVIDENCE_MANIFEST.md) — machine-readable evidence contract.

The M30 overlay reuses generic Exynos mobile handoff (`CONFIG_TARGET_EXYNOS_MOBILE`) and adds only evidence-backed M30 code:

```text
uboot-m30lte/profiles/samsung/m30lte/profile.env                  buildable source-level profile
uboot-m30lte/profiles/samsung/m30lte/u-boot/files/
  configs/m30lte_defconfig                                       M30 target configuration
  dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts             M30 source-level DTS
  board/samsung/m30lte/                                          M30 board glue
uboot-m30lte/patches/m30lte/                                     board-hook patch for pinned U-Boot
uboot-m30lte/scripts/verify-m30-evidence.py                      evidence gate
uboot-m30lte/scripts/m30_board.py + validate-m30-board.py        host-side structural checks
uboot-m30lte/tests/                                              scaffold, evidence and board tests
```

No A30, A40s, Exynos7870 or Exynos850 configuration is used as M30 configuration. No clock table, DDR timing, pinmux, regulator, DRAM map, payload address or USB PHY value was invented.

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

## Build and checks

```sh
# Offline, host-only:
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/verify-m30-evidence.py
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/validate-m30-board.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/check-scaffold.py
bash -n uboot-m30lte/scripts/build-m30lte.sh

# Gated AArch64 source-level build:
uboot-m30lte/scripts/build-m30lte.sh
```

The build wrapper runs the evidence gate on the defconfig, DTS and board C file, runs the structural validator, then builds from pinned source under ignored `uboot-m30lte/build/`. It stops before `make` if any value is unregistered, prohibited, UNKNOWN or INFERRED. Outputs are `build/release/u-boot-m30lte.bin` and `build/release/SHA256SUMS`. **This is a source-level artifact only.**

## Release automation

`.github/workflows/uboot-m30lte-release.yml` (repository-root workflow, required by GitHub Actions; outputs stay under `uboot-m30lte/`) contains reproducible, fail-closed **GitHub Releases** automation for the existing `tejaskhanna989/ios-m30lte` repository. It requires a verified build; generates `SHA256SUMS`; attaches release artifacts + checksums to versioned `m30lte-uboot-v*` tag releases; runs no physical commands. **It has not run, no tag/release exists, no artifact is claimed verified, and no commit or push was performed.** Releases must not be published until build + artifacts + checksums + hardware results are verified and separately authorized.

## Prohibitions

No flashing, erase, format, repartition, BOOT/USERDATA/SYSTEM/RECOVERY modification, partition reads/writes, BOOT backup, physical operation, secure-boot bypass, or pushes. Passing the evidence gate is not proof of hardware functionality.
