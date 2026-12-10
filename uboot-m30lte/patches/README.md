# M30-specific U-Boot patches

Empty. No patch has been created or verified.

- Keep shared HakiOS changes in `references/hakios-uefi/u-boot/patches/hakios.patch`; **do not modify `references/`.**
- Put only M30-specific upstream U-Boot changes in `uboot-m30lte/patches/m30lte/`, applied after shared patches in recorded order.
- Every patch needs source + reason + target pinned U-Boot revision + test evidence + license/provenance.
- No donor A30/A40/A55/A5XELTE/SWEET, Qualcomm SM7325, MediaTek, BCM2837, or other-board address/register/clock/pin/cache/PSCI/DRAM patch.
- No secure-boot bypass, physical-partition commands, BOOT modification, USERDATA/SYSTEM/RECOVERY writes, erase, format, repartition, or flashing.
- No invented hardware value. Unknown remains unknown.
