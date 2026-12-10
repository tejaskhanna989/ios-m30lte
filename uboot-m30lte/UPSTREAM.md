# Upstreams and provenance

## Shared U-Boot / HakiOS infrastructure

Source integrated read-only as `uboot-m30lte/shared/` from `references/hakios-uefi`, upstream checkout `93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c`. Remote: `https://github.com/oosexgang/hakios-uefi.git`. **Original reference was not modified; the integrated copy is attributed and pinned here.**

Relevant shared files:

```text
references/hakios-uefi/u-boot/BASE                 v2026.07
references/hakios-uefi/u-boot/BASE_COMMIT          ece349ade2973e220f524ce59e59711cc919263f
references/hakios-uefi/u-boot/apply.sh
references/hakios-uefi/u-boot/build.sh
references/hakios-uefi/u-boot/pack.py
references/hakios-uefi/u-boot/patches/hakios.patch
references/hakios-uefi/u-boot/files/
references/hakios-uefi/docs/porting-a-board.md
references/hakios-uefi/platform/profile.env.example
```

Upstream U-Boot source destination is scratch `uboot-m30lte/build/u-boot-m30lte-src`, not `references/`. Board output is scratch `uboot-m30lte/build/`. Build artifacts are release outputs only after verification, not source.

## M30 evidence inspected

- Active workspace `~/Projects/iOS-M30LTE`: one root Git repository with integrated `arch/`, `kernel/`, `tools/`, `workbench/`, `xnu/`, `xnu-deps/`, `m30lte/`, `m30lte/PROVENANCE.md`, `m30lte/HARDWARE.md`, `docs/BOOT_PROCESS.md`, `docs/ROADMAP.md`, and `kernel-patches/`. The old archive remains at `~/Projects/m30lte-ios/` until separately reviewed.
- `old-main`, read-only XNU-8796 M30 + physical + contradiction history.
- `references/hakios-xnu-kernel`, `origin/u-boot` in `references/hakios-sm7325`, `references/xnu-kernel-mtk-helio`, other donor references; no M30 U-Boot profile verified.
- Exact-model source `https://github.com/akhil1999/android_kernel_samsung_m30lte`, revision `095206579f69121278ed1dd5fd0d7975c0705c6a`, source-level only.
- `akhil1999/pbrp_device_samsung_m30lte`, `akhil1999/twrp_device_samsung_m30lte`, source-level `m30lte` + SM-M305F only.

No value is inferred from A30/A40/A55/A5XELTE/SWEET, Qualcomm SM7325, MediaTek, BCM2837, or another phone. No hardware constant is promoted.

## Releases

Repository-root `uboot-m30lte/` content; existing repository `tejaskhanna989/ios-m30lte`. No separate repo. Versioned tag pattern `m30lte-uboot-v*`. Release outputs `u-boot-m30lte.bin` + `SHA256SUMS`. **No release is created or published.** Automation is fail-closed on verified build + `M30_UBOOT_RELEASE_VERIFIED=true`. No commit or push.
