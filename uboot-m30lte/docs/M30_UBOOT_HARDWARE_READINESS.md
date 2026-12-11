# M30 U-Boot Hardware Readiness Assessment

## Executive Summary

**Classification**: All subsystems classified as `UNKNOWN` or `VERIFIED-at-DTS-level-only`. No subsystem has runtime hardware verification. The implementation is source-level only; no hardware claims are made.

---

## Subsystem Readiness Table

| Subsystem | Source implemented | Hardware evidence | Runtime verified | Status |
|---|---|---|---|---|
| **UART** | `uart2-bus` registered (gpq0-3/4, pin-function=2, pud=0); `samsung,exynos7885-uart` DTS node | DTS source-level only (no runtime register access verified) | No | `UNKNOWN` |
| **DRAM** | DRAM banks: `0x80000000 size 0x3DA00000` + `0xC0000000 size 0x40000000`; `samsung,exynos7885-dram` DTS; `VENDOR_DRAM_BANKS` VERIFIED | Vendor DTS source (exact-model); `androidboot.dram_info=%02X,%02X,%02X,%s` from S-Boot disassembly | `DRAM_POST_SBOOT_MAP` UNKNOWN — no read-only M30 hardware memory map | `UNKNOWN` |
| **eMMC** | `dwmmc0@13500000` with HS200/HS400 and 8-bit properties; `samsung,exynos7885-emmc` DTS; 21 verified DTS properties | Vendor DTS source (exact-model SM-M305F); partition layout from preserved logs (mmcblk0p12) | No runtime verification on target hardware; S-Boot partition loading observed in preserved logs only | `UNKNOWN` |
| **USB controller** | `usb@13600000`; DWC3; `samsung,exynos-dwusb`; `samsung,exynos-usbdrd-phy`; DWCD3 config VERIFIED | DTS source-level; `VENDOR_USB_NODE` = `usb@13600000 okay; phy@135D0000 okay; samsung,exynos-dwusb; samsung,exynos-usbdrd-phy; dwc3` | No; USB PHY intentionally unavailable; `CONFIG_EXYNOS_USBDRD_PHY` not set; DWC3 without functional PHY | `UNKNOWN` |
| **USB PHY** | `samsung,exynos7885-usb-phy` at 3 register ranges (0x135D0000/0x200, 0x135E0000/0x1000, 0x135F0000/0x800); PMU syscon; phy_version=0x300; has_combo_phy=1 | DTS source-level (EXYNOS7885 variant registered on M30); `VENDOR_USB_PHY` VERIFIED | No; `CONFIG_EXYNOS_USBDRD_PHY` not set; PHY driver code exists but is not compiled/included for M30; fails closed every operation | `UNKNOWN` |
| **Clock/reset** | `samsung,exynos7885-clock` at 0x12060000; 1 clock cell; acpm-ipc-channel=0; 26 MHz osc VERIFIED | DTS source-level (exact-model); `VENDOR_OSCCLK_26MHZ` = 26000000 | No runtime verification; clock gating rates and reset sequences not tested on hardware | `UNKNOWN` |
| **Pin control** | `samsung,exynos7885-pinctrl` at 0x11CB0000 (primary) + 0x13430000 (secondary); 20+ verified pinmux groups; `samsung,exynos7885-pinctrl` DTS node | DTS source-level (exact-model); `VENDOR_PINCTRL_CONTROLLER` + `VENDOR_PINCTRL_CONTROLLER_2` VERIFIED | No runtime verification; pinmux configuration source-level only; uart2-bus pins gpq0-3/4 configured but not tested on hardware | `UNKNOWN` |
| **GIC/timer** | `arm,cortex-a15-gic`; `arm,cortex-a9-gic`; PPIs 13, 14, 11, 10; declared clock-frequency 26000000 | DTS source-level (generic Exynos mobile framework); `VENDOR_GIC_COMPATIBLE` + `VENDOR_TIMER_DECLARATION` VERIFIED | No runtime verification; GIC initialization and timer counters not tested on target | `UNKNOWN` |
| **Device tree** | `samsung,exynos7904-m30lte.dts` — exact-model vendor DTS; all above nodes present | **Exact-model source** for SM-M305F; pinned to pinned U-Boot revision `ece349ade2973e220f524ce59e59711cc919263f` | No; `UPSTREAM_NO_M30_TARGET` = no Exynos7904/m30lte DTS or defconfig at pinned revision; DTS is source-level reference only | `SOURCE-LEVEL ONLY` |
| **Image loading** | Fail-closed `m30lte_image_check.h/.c`; 5 format tests; LMB payload staging; `m30lte_ram_boot` command | Framework implemented and 79/79 tests passing; `SBOOT_IMAGE_FORMAT` = UNKNOWN; format validation rejects unverified inputs | No hardware verification; image format not identified for U-Boot booting; all checks fail closed | `UNKNOWN` |
| **Kernel handoff** | `bootm` with LMB staging; `m30lte-ram-boot` → `hakios load` → `hakios boot`; entry address placeholder | Code compiled and tested host-only; `UBOOT_ENTRY_ADDRESS` = UNKNOWN; no verified entry contract from S-Boot | No hardware verification; entry address not established; `ENTRY_EL_CACHE_STATE` = UNKNOWN | `UNKNOWN` |

---

## Memory and Processor State Requirements

| Requirement | Value | Evidence Source | Status |
|---|---|---|---|
| **DRAM base** | `0x80000000` (from `VENDOR_DRAM_BANKS`) | VERIFIED — vendor DTS | Partial |
| **DRAM size** | `0x3DA00000` + `0x40000000` (from `VENDOR_DRAM_BANKS`) | VERIFIED — vendor DTS | Partial |
| **DRAM POST-SBOOT map** | `None` | `DRAM_POST_SBOOT_MAP` = UNKNOWN, value=null | **Blocker** |
| **Reserved memory** | `framebuffer at 0xEC000000 size 0x1400000` + modem, CP log, GNSS, security, audio regions | `VENDOR_RESERVED_MEMORY` VERIFIED | Known |
| **Secure memory regions** | Not separately mapped in DTS | No evidence | `UNKNOWN` |
| **U-Boot relocation area** | `0xF0000000` max 64 MiB (`PAYLOAD_BASE_DESIGN`) | `PAYLOAD_BASE_DESIGN` VERIFIED — design value only | Design value; not hardware-verified |
| **Stack** | Not established | No evidence | `UNKNOWN` |
| **Heap** | Not established | No evidence | `UNKNOWN` |
| **Kernel payload range** | UNKNOWN | Prior 0xffffff80f8e00000 claim was an ASCII string artifact; no verified S-Boot->U-Boot kernel payload contract | **Blocker** |
| **Ramdisk range** | `0xffffff80fa000000` (from S-Boot) | S-Boot disassembly: ramdisk at `0xffffff80fa000000` | S-Boot observation; not U-Boot contract |
| **DTB range** | From boot image header offset 0x20 | S-Boot disassembly | S-Boot observation; not U-Boot contract |
| **LMB reservations** | `m30lte_lmb_reserve()` reserves for kernel, ramdisk, DTB | U-Boot source code | Verified in host tests only |
| **Non-overlap requirements** | `PAYLOAD_NON_OVERLAP` = UNKNOWN, value=null | Evidence manifest | **Blocker** |
| **Entry address** | Not established | `UBOOT_ENTRY_ADDRESS` = UNKNOWN, value=null | **Blocker** |
| **Exception level** | Not established | `ENTRY_EL_CACHE_STATE` = UNKNOWN, value=null | **Blocker** |
| **MMU/cache state** | Not established | `ENTRY_EL_CACHE_STATE` = UNKNOWN, value=null | **Blocker** |
| **Interrupt controller state** | Not established | No evidence | `UNKNOWN` |
| **Timer state** | Not established | `CNTFRQ_EL0_RUNTIME` = UNKNOWN, value=null | **Blocker** |

### LMB Staging Safety Assessment

**Can the existing LMB staging implementation be considered safe with the currently known memory map?**

**No.** The LMB staging implementation cannot be considered safe because:

1. `DRAM_POST_SBOOT_MAP` is UNKNOWN — no read-only memory-map capture from authorized M30 hardware exists to confirm U-Boot-safe DRAM reservations after S-Boot
2. `PAYLOAD_NON_OVERLAP` is UNKNOWN — no authorized post-S-Boot memory map to confirm no overlap between U-Boot, kernel, ramdisk, and reserved regions
3. `UBOOT_ENTRY_ADDRESS` is UNKNOWN — no verified entry address contract from S-Boot
4. `ENTRY_EL_CACHE_STATE` is UNKNOWN — no exception level, MMU, or cache state at U-Boot entry
5. `CNTFRQ_EL0_RUNTIME` is UNKNOWN — no runtime timer frequency verification

**Known (VERIFIED) only**:
- DRAM banks: `0x80000000 size 0x3DA00000` + `0xC0000000 size 0x40000000` (vendor DTS)
- Reserved memory: `framebuffer at 0xEC000000 size 0x1400000` plus modem, CP log, GNSS, security, audio (vendor DTS)
- `PAYLOAD_BASE_DESIGN` = 0xF0000000, maximum 64 MiB (design value)
- LMB reservation code structure (host-compiled and tested)

**Unknown (null) — cannot authorize**:
- All DRAM runtime parameters after S-Boot
- All memory overlap constraints
- All processor state requirements at entry
- All timer/frequency values at runtime

---

## RAM-Only Fastboot Path Assessment

| Component | Status | Evidence |
|---|---|---|
| `m30lte-ram-boot` command registration | ✅ Compiled | `cmd_m30lte_ram_boot` in `m30lte_ram_boot_cmd.c` |
| USB transport prerequisites | ❌ Fails closed | USB PHY not enabled; `CONFIG_EXYNOS_USBDRD_PHY` not set; DWC3 without functional PHY |
| Image-format validation | ✅ Fail-closed | `m30lte_image_check()` rejects all formats until `SBOOT_IMAGE_FORMAT` VERIFIED |
| CRC32 checks | ✅ Enforced | `test_crc32_check_always_rejects_unverified` passes |
| Payload-size limits | ✅ Enforced | `test_payload_size_rejected_unverified` passes |
| Memory reservation | ✅ LMB-based | `m30lte_ram_boot()` uses LMB-allocated buffer only; no MMC write |
| Address-range validation | ✅ Fail-closed | `test_entry_address_rejected_unverified` passes |
| Kernel entry validation | ✅ Fail-closed | `m30lte_sboot_check_entry_address()` returns `-EINVAL` |
| Failure behavior | ✅ Documented | All paths return error; no storage write on failure |
| Storage write disabled | ✅ Preserved | `CONFIG_MMC_WRITE` not set; `CONFIG_CMD_MMC_SWRITE` not set; `apply.sh` gates all writes; full code search confirms zero storage-write functionality |
| USB enumeration | ❌ Not functional | DWC3 registered but no functional PHY; `s3c2410_udc` not referenced; `CONFIG_USB_GADGET` not set for M30 |

**Conclusion**: The RAM-only Fastboot path (`m30lte-ram-boot → hakios load → hakios boot`) is **compiled and tested at source level** with fail-closed validation, but **cannot be exercised on actual hardware** because:
1. USB PHY not enabled on M30 (DWC3 without functional PHY)
2. `SBOOT_IMAGE_FORMAT` UNKNOWN — all image formats rejected
3. `UBOOT_ENTRY_ADDRESS` UNKNOWN — no entry address contract
4. All 7 UNKNOWN records block the path

The path is **source-verified safe** (no storage writes, no unverified values, fail-closed on all inputs) but **hardware-unreachable** without resolving the UNKNOWN records.

---

## No unverified values invented

All DTS-derived values come from the exact-model vendor DTS for SM-M305F/Exynos7904. No donor device values (Exynos7870, Exynos7885, etc.) are silently entered. All UNKNOWN records preserve `value=null` in the evidence manifest.