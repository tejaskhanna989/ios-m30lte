# M30LTE U-Boot configuration

No verified `m30lte_defconfig`, Kconfig fragment, `CONFIG_*` value, DRAM script, DTB, or board register map is claimed.

`m30lte_defconfig.template` is commentary only, **not** a U-Boot defconfig. Do not rename it to `m30lte_defconfig` or invoke `make m30lte_defconfig` until an actual verified upstream target or M30 board target exists.

Likely staging destination, pending verified upstream layout, is:

```text
uboot-m30lte/profiles/samsung/m30lte/u-boot/files/configs/m30lte_defconfig
```

Copy reusable shared HakiOS configuration only after confirming it does not enable unverified Qualcomm, MediaTek, framebuffer, storage, network, sound, touch, CPU, memory, PSCI, GIC, clock, pin, regulator, secure, or physical-partition features. Unknown remains unknown.
