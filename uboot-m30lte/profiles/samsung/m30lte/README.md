# `samsung/m30lte` profile — UNVERIFIED scaffold

Target only: Samsung Galaxy M30 SM-M305F `m30lte`, Exynos7904/S5E7904.  
Profile path expected by shared HakiOS U-Boot `apply.sh` / `build.sh`: `samsung/m30lte`.

No `profile.env` is provided. `profile.env.template` is intentionally **not buildable**. `m30lte_defconfig` name in it is a planned target name, not evidence that upstream U-Boot has `m30lte_defconfig`, an M30 board, or an Exynos7904 profile.

## Verified source clues, not U-Boot verification

- Exact model kernel repository `akhil1999/android_kernel_samsung_m30lte`, revision `095206579f69121278ed1dd5fd0d7975c0705c6a`, identifies SM-M305F/M + `m30lte`; shipped Linux 4.4.177 DTS `exynos7904-m30lte*` can be inspected for vendor-kernel evidence.
- Vendor kernel source has PSCI `method=smc`, GICv2 + `arm,cortex-a15-gic`, eMMC `dwmmc0@13500000`, framebuffer reserved `0xec000000`, display 1080×2340. **No value is transferred to U-Boot without checking U-Boot bindings + current hardware.**
- Recovery board trees `akhil1999/pbrp_device_samsung_m30lte`, `akhil1999/twrp_device_samsung_m30lte` identify `m30lte` + SM-M305F; not U-Boot ports.
- Samsung secure boot + S-Boot packaging restrictions remain unknown; no RAM-boot assumption.

## Files shared `apply.sh` would read only after verified profile creation

```text
profile.env                         required; copy from profile.env.template only after verified target
u-boot/files/                       M30 U-Boot overlay destination
u-boot/files/configs/m30lte_defconfig   verified U-Boot defconfig destination
u-boot/files/board/...              verified board destination
u-boot/files/dts/upstream/...       verified DTS destination
```
