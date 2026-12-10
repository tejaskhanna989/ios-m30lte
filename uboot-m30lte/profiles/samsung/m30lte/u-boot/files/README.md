# M30LTE U-Boot overlay destination

No generated upstream files are kept here yet. Verified M30 additions will be applied by shared `references/hakios-uefi/u-boot/apply.sh` from this directory into a **scratch checkout under `uboot-m30lte/build/`, never into `references/`**.

Candidate destinations inside pinned U-Boot, only after verifying upstream names and M30 hardware:

```text
configs/m30lte_defconfig
board/samsung/m30lte/Kconfig
board/samsung/m30lte/Makefile
board/samsung/m30lte/m30lte.c
arch/arm/dts/... or arch/arm64/dts/...  (use actual pinned U-Boot layout)
drivers/...                               (only verified controller drivers or separate patches)
```

Do not add placeholder register addresses, clocks, pins, regulators, DRAM parameters, DTB, framebuffer, eMMC, PSCI, GIC, timer, CPU, secure-boot, or RAM-boot values. Keep M30 changes in `uboot-m30lte/patches/m30lte/` or this M30 overlay; shared `references/hakios-uefi` remains unchanged.
