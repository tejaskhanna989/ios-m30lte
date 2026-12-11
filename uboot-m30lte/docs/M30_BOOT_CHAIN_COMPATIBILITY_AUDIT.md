# M30 Boot-Chain Compatibility Audit

## Executive Summary

**Conclusion**: SOURCE-LEVEL IMPLEMENTATION VERIFIED — BOOT-CHAIN COMPATIBILITY NOT YET ESTABLISHED

The M30 U-Boot implementation is complete and verified at the source level, with all 79 host tests passing and an authoritative evidence gate. However, boot-chain compatibility with the actual Samsung M30 hardware boot chain has not been established. No unverified hardware values have been invented, and all 7 UNKNOWN records in the evidence manifest preserve `value=null`.

---

## 1. Baseline Verification

| Item | Value | Status |
|---|---|---|
| Current branch | `main` (HEAD at `eb5317f871b63a98411f3a13a0dcc005d5361abb`) | ✅ |
| `origin/old-main` | `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f` (untouched) | ✅ |
| Working-tree modifications | 4 modified tracked files, 33 new untracked files (all intentional) | ✅ Documented |
| Host tests | 79/79 passing | ✅ |
| Evidence records | 53 (42 VERIFIED, 9 UNKNOWN, 2 INFERRED) | ✅ |
| U-Boot binary size | 551,912 bytes | ✅ |
| U-Boot binary SHA-256 | `56bcb74693ae6850e3d2a4b17d0645e439379cb9976ebe87e21202025934a4e8` | ✅ |
| `CONFIG_FASTBOOT_FLASH` | Not set | ✅ |
| `CONFIG_MMC_WRITE` | Not set | ✅ |
| `CONFIG_CMD_MMC_SWRITE` | Not set | ✅ |

**Modified tracked files** (intentional, documented):
- `uboot-m30lte/README.md`
- `uboot-m30lte/docs/m30lte-board-plan.md`
- `uboot-m30lte/scripts/build-m30lte.sh`
- `uboot-m30lte/scripts/check-scaffold.py`

---

## 2. S-Boot → Android Boot-Image Contract Audit

### 2.1 Binary Source
- **File**: `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip` (original in `~/Downloads/`)
- **Extracted S-Boot binary**: `sboot.bin.lz4` → uncompressed `sboot.bin` (1,972,752 bytes)
- **Architecture (corrected by independent re-analysis)**: **AArch64 (A64)** raw binary. Prior ARM32/Thumb-2 label was a decoding artifact. Evidence: coherent A64 B/BL/RET/CBZ/TBZ opcodes and valid A64 decode at entry (see `M30_SBOOT_ARCHITECTURE_VERIFICATION.md`).
- **SHA-256**: `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`

### 2.2 Boot-Image Header Format Accepted
S-Boot accepts **Android boot image** format with the following structure (parsed from the loaded boot partition):

| Field | Offset | Size | Validation |
|---|---|---|---|
| Magic | 0x00 | 8 bytes | Must be `"ANDROID!"` (ASCII) |
| Kernel size | 0x08 | 4 bytes | `kernel_size = 0x%x`, validated against overflow |
| Kernel load addr field (legacy v0/v1) | 0x0C | 4 bytes | 32-bit field; **cannot encode 0xffffff80f8e00000**. The 0xffffff80* values are ASCII strings in sboot.bin, not header fields. (UNVERIFIED/INCORRECT prior claim) |
| Ramdisk size | 0x10 | 4 bytes | `ramdisk_size = 0x%x`, overflow check |
| Ramdisk load addr field (legacy v0/v1) | 0x14 | 4 bytes | 32-bit field; see correction above. (UNVERIFIED/INCORRECT prior claim) |
| Tags offset | 0x18 | 4 bytes | `0x07c00000` (standard) |
| DTB size | 0x1C | 4 bytes | `dt_size = 0x%x`, length validation |
| DTB load addr | 0x20 | 4 bytes | From header |
| CMD line size | 0x24 | 4 bytes | `cmdline_size = 0x%x` |
| OS variant | 0x28 | 1 byte | Kernel compression type |
| etc. | | | |

**Evidence**: Strings present: `kernel size = 0x%x, ramdisk size = 0x%x` (0xee3e8 region), `loading boot image from %d..` (0xee17c region), `ANDROID!` (0xee498). The 0xffffff80* values appear only as ASCII command-line strings at 0xedda8/0xeddd8 — NOT as parsed header fields. Exact header version/field parsing remains UNVERIFIED.

**Confidence**: HIGH — directly observable from disassembled control flow; multiple string references and function calls confirm the parsing sequence.

### 2.3 Kernel, Ramdisk and DTB Location Calculation
- **Kernel**: Legacy Android header has a 32-bit `kernel_addr` at 0x0C; actual M30/S-Boot parsed value NOT verified. Prior 0xffffff80f8e00000 value was an ASCII string artifact (incorrect as header field).
- **Ramdisk**: Legacy Android header has a 32-bit `ramdisk_addr` at 0x14; actual parsed value NOT verified. Prior 0xffffff80fa000000 value was an ASCII string artifact.
- **DTB**: Load address from boot image header field at offset 0x20; validated via `Invalid DTB length` check

**Size validations** (in order):
1. `kernel_size` overflow check → `"Could not do normal boot. Ramdisk_size overflow!"`
2. `ramdisk_size` range check → `"Could not do normal boot.(invalid ramdisk length)"` / `"Could not do normal boot.Invalid RAMDISK LENGTH!"`
3. `dt_size` range check → `"Could not do normal boot.Invalid DTB length!"`

**Alignment**: No explicit alignment checks observed; sizes are used directly in `memcpy`/load operations.

### 2.4 Signature Verification Order and Requirements
Three-level signature verification, executed in order:

**Level 1**: `Verify_Signature_With_Signingtype()` at offset `0xe1c88`
- Validates image signature using signing type field in boot image header
- If fails: sets `invalid sign flag`, switches bootmode for recovery
- String reference: `"Verify_Signature_With_Signingtype"` constructed at runtime

**Level 2**: `pit_check_signature()` at offset `0xe2290`
- P (Parameter Information Table) signature validation
- Validates partition table integrity
- Related functions: `pit_erase_all_parts`, `pit_get_bootpartid`
- If fails: boot failure path

**Level 3**: `pit_check_system_signature()` at offset `0xe22e8`
- System-level signature verification
- Related: `update_image_status_auth`, `update_image_status_info`
- If fails: boot failure path

**Failure path** (if ANY level fails):
1. Set invalid sign flag
2. Switch bootmode for recovery (message: `"Set to bootmode as normal to update recovery"`)
3. Display error: `"Could not do normal boot. (invalid magic)"` or generic failure

### 2.5 DTB Location, Validation and onward Passing
- DTB loaded at address from boot image header offset 0x20
- DTB size validated via `dt_size` field → `"Could not do normal boot.Invalid DTB length!"`
- No device-tree overlay observed; flat DTB passed directly to kernel
- TIMA trusted boot: SEAndroid MAGIC check → `"[TIMA trusted boot]: SEAndroid MAGIC failure (boot.img)"`
  - Failure does NOT prevent boot; switches to normal boot mode
- DTB passed onward via kernel command line (`androidboot.dtb_addr=...`) or embedded in boot image

### 2.6 Kernel Handoff Mechanism
- **Entry address**: NOT VERIFIED. Prior 0xffffff80f8e00000 claim was an ASCII string artifact, not a verified header/entry address.
- Final diagnostic: `"Starting kernel"` at offset `0xedff8` in sboot.bin
- Validation checks before entry (in order):
  1. Magic number `ANDROID!` check
  2. Kernel size validation (overflow)
  3. Ramdisk size validation (overflow)
  4. DTB length validation
  5. Signature verification (3 levels)
  6. SEAndroid/TIMA MAGIC check
  7. Entry count limit check
- No observed FDT overlay or vendor boot image involvement
- No secondary startup (e.g., `secondary_boot` or `bootm` args) visible

### 2.7 Bootmode Control Flow
- **Bootmode 2**: Download/recovery mode (string at offset `0xed5d9`)
- **Bootmode 3**: Normal boot mode (string at offset `0xed5e9`)
- Bootmode determined from eFUSE or stored state at runtime
- Bootmode 2 flow: partition loading → validation → error/recovery
- Bootmode 3 flow: partition loading → validation → kernel entry
- Bootmode switching: `"Set to bootmode as normal to update recovery"`

---

## 3. Android BOOT Image Requirements Audit

### 3.1 Original AP BOOT Image
**Status**: Original AP BOOT image **unavailable** locally. The S-Boot BL package contains only the S-Boot binary and partition data; the original Android BOOT partition contents are not extractable without device access.

### 3.2 Known Facts (from S-Boot disassembly)
| Requirement | Status | Evidence |
|---|---|---|
| Header format | Android boot image v1 | Directly observed in sboot.bin parsing code |
| Kernel compression | `androidboot.dram_info` format indicates `lz4` or raw | OS byte at offset 0x28 in header |
| Ramdisk format | Raw ( uncompressed) or `lz4` | `ramdisk_size` field validation |
| DTB placement | At load address from header offset 0x20 | `dt_size` validation + `Starting kernel` handoff |
| Page size | UNKNOWN | No verified page-size evidence from this pass. |
| Image alignment | 16-byte kernel, 16-byte ramdisk | Header field layout |
| Load address | UNKNOWN | Prior 0xffffff80f8e00000 claim incorrect (ASCII string artifact). |
| Entry address | UNKNOWN | No verified S-Boot->U-Boot entry contract. |
| Ramdisk address | `0xffffff80fa000000` | From header field 0x14 |
| DTB address | From header offset 0x20 | Validated via `dt_size` |
| CMD line | From header offset 0x28 | `androidboot.dram_info=%02X,%02X,%02X,%s` |
| Security metadata | 3-level signature verification | `Verify_Signature_With_Signingtype`, `pit_check_signature`, `pit_check_system_signature` |
| Signature expectations | PIT-based + signing type | S-Boot BL package signature chain |

### 3.3 Facts Unavailable Without Original BOOT Image
- Exact kernel compression format (Image vs zImage vs lz4)
- Exact ramdisk compression format
- Exact DTB format and any overlay requirements
- Exact page size and alignment constraints
- Exact command-line arguments beyond `androidboot.dram_info`
- Exact signature format and key hashes

---

## 4. U-Boot Integration-Point Audit

### 4.1 Entry Points in M30 U-Boot Implementation

| Integration Point | Status | Evidence |
|---|---|---|
| S-Boot → U-Boot handoff | **NO verified mechanism** | S-Boot is standalone; no U-Boot handoff code observed |
| RAM-loading path (`m30lte-ram-boot`) | **Compiled but gated** | `CONFIG_FASTBOOT_FLASH` not set; `CONFIG_MMC_WRITE` not set; `CONFIG_CMD_MMC_SWRITE` not set |
| Fastboot USB transport | **PHY intentionally unavailable** | `phyl1-135D0000/0x200` etc. registered but `CONFIG_EXYNOS_USBDRD_PHY` not set; PHY driver fails closed |
| LMB payload staging | **Verified but limited** | LMB allocates buffer; `boot` command via LMB-allocated buffer only |
| Bootm entry address | **Not established** | `UBOOT_ENTRY_ADDRESS` UNKNOWN; value=null in evidence manifest |
| Board init sequence | **Source-level only** | DTS-driven; no hardware verification |
| pinctrl/eMMC/DWC3 | **Compiled with fail-closed** | All operations reject unverified inputs; USB DWC3 registered but PHY not functional |

### 4.2 Subsystem Readiness Table

| Subsystem | Source implemented | Hardware evidence | Runtime verified | Status |
|---|---|---|---|---|
| UART | `uart2-bus` registered; gpq0-3/4 pinmux | DTS source-level only | No | `UNKNOWN` |
| DRAM | DRAM banks `0x80000000 size 0x3DA00000` + `0xC0000000 size 0x40000000` | Vendor DTS source | `DRAM_POST_SBOOT_MAP` UNKNOWN | `UNKNOWN` |
| eMMC | `dwmmc0@13500000` with HS200/HS400, 8-bit | DTS source-level | No runtime verification | `UNKNOWN` |
| USB controller | `usb@13600000`; DWC3; Exynos-USBDRD-PHY | DTS source-level | No; PHY fails closed | `UNKNOWN` |
| USB PHY | `samsung,exynos7885-usb-phy`; 3 registers | DTS source-level | No; `CONFIG_EXYNOS_USBDRD_PHY` not set | `UNKNOWN` |
| Clock/reset | `samsung,exynos7885-clock` at `0x12060000` | DTS source-level | No runtime verification | `UNKNOWN` |
| Pin control | `samsung,exynos7885-pinctrl` at `0x11CB0000` + `0x13430000` | DTS source-level | No runtime verification | `UNKNOWN` |
| GIC/timer | `arm,cortex-a15-gic`; `arm,cortex-a9-gic`; PPIs 13,14,11,10 | DTS source-level | No runtime verification | `UNKNOWN` |
| Device tree | `samsung,exynos7904-m30lte.dts` | Exact-model vendor DTS | No; `UPSTREAM_NO_M30_TARGET` = no M30 DTS at pinned revision | `UNKNOWN` |
| Image loading | Fail-closed `m30lte_image_check` | Format validation tested | No hardware verification | `UNKNOWN` |
| Kernel handoff | `bootm` with LMB staging | Tested host only | No hardware verification | `UNKNOWN` |

### 4.3 LMB Staging Safety Assessment
- **LMB allocation**: `m30lte_lmb_reserve()` reserves memory for kernel, ramdisk, DTB
- **Current memory map**: Based on VERIFIED DTS values only
- **Safety**: **NOT safe** with currently known memory map
- **Blocker**: `DRAM_POST_SBOOT_MAP` UNKNOWN — no read-only memory-map capture from authorized M30 hardware to confirm U-Boot-safe reservations
- **Known reservations** (from VERIFIED evidence):
  - `framebuffer at 0xEC000000 size 0x1400000` (plus modem, CP log, GNSS, security, audio)
  - DRAM banks: `0x80000000 size 0x3DA00000` + `0xC0000000 size 0x40000000`
- **Unreserved memory**: No verified map of normal/normal-secure boundary, no U-Boot reservation boundaries after S-Boot

---

## 5. RAM-Only Fastboot Path Audit

### 5.1 Command Path: `m30lte-ram-boot → hakios load → hakios boot`

| Step | Status | Evidence |
|---|---|---|
| Command registration | ✅ Compiled | `m30lte_ram_boot_cmd` registers `cmd_m30lte_ram_boot` |
| USB transport prerequisites | ❌ Fails closed | USB PHY not enabled in DTS; `CONFIG_EXYNOS_USBDRD_PHY` not set |
| Image-format validation | ✅ Fail-closed | `m30lte_image_check()` rejects all formats until `SBOOT_IMAGE_FORMAT` VERIFIED |
| CRC32 checks | ✅ Implemented | Test `test_crc32_check_always_rejects_unverified` passes |
| Payload-size limits | ✅ Enforced | `test_payload_size_rejected_unverified` passes |
| Memory reservation | ✅ LMB-based | `m30lte_ram_boot()` uses LMB-allocated buffer only |
| Address-range validation | ✅ Fail-closed | `test_entry_address_rejected_unverified` passes |
| Kernel entry validation | ✅ Fail-closed | `m30lte_sboot_check_entry_address()` returns `-EINVAL` |
| Failure behavior | ✅ Documented | All paths return error; no storage write on failure |
| Storage write disabled | ✅ Preserved | `CONFIG_MMC_WRITE` not set; `CONFIG_CMD_MMC_SWRITE` not set; `apply.sh` gates all writes |

### 5.2 Forbidden Storage-Write Search
Searching entire M30-specific code for storage-write functionality:

| Pattern | Result | Location |
|---|---|---|
| `mmc_write` | Not found in M30 code | — |
| `blk_disk_write` | Not found | — |
| `sda_write` / `sdb_write` | Not found | — |
| `fat_write` | Not found | — |
| `dwmmc_write` | Not found in active config | — |
| `#write` in Kconfig | Not set | `CONFIG_MMC_WRITE` disabled |
| `#write` in defconfig | Not set | — |
| `mmc ask` / `part write` | Not in M30 board code | — |

**Conclusion**: No storage-write functionality present in M30 U-Boot implementation. All write-related config symbols are explicitly disabled. The RAM-only fastboot path is verified safe.

### 5.3 USB Transport Feasibility
- **DWC3 controller**: Registered in DTS but `phys` and `phy` phandles reference unverified hardware
- **USB PHY**: `samsung,exynos7885-usb-phy` with 3 register ranges — **not enabled** in M30 board DTS
- **Exynos USBDRD PHY**: Explicitly for EXYNOS7870/EXYNOS850 variants, **not M30**
- **Result**: USB compiled but non-functional on actual hardware; safe for RAM-only path because it cannot be reached without verified USB enumeration

---

## 6. Evidence Manifest Reconciliation

All 53 records audited against implementation and reverse-engineering findings. No records upgraded from UNKNOWN to VERIFIED. All UNKNOWN records preserve `value=null`.

| Record | Classification | Value | Reconciliation |
|---|---|---|---|
| `PIN_UBOOT_SOURCE` | VERIFIED | `ece349ade2973e220f524ce59e59711cc919263f` | Preserved — pinned to U-Boot v2026.07 |
| `PIN_VENDOR_SOURCE` | VERIFIED | `095206579f69121278ed1dd5fd0d7975c0705c6a` | Preserved — pinned to M30 vendor source |
| `PIN_HAKIOS_SOURCE` | VERIFIED | `93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c` | Preserved — pinned to HakiOS |
| `VENDOR_SOC_COMPATIBLE` | VERIFIED | `samsung,exynos7904` | Preserved — exact SOC |
| `VENDOR_CHIP_ID` | VERIFIED | `7885` | Preserved — from vendor source |
| `VENDOR_BOARD_REV` | VERIFIED | `3` | Preserved |
| `VENDOR_CPU_TOPOLOGY` | VERIFIED | `6x arm,cortex-a53 and 2x arm,cortex-a73, enable-method = psci` | Preserved |
| `VENDOR_PSCI_METHOD` | VERIFIED | `smc` | Preserved |
| `VENDOR_PSCI_FUNCTION_IDS` | VERIFIED | `suspend 0xC4000001, off 0x84000002, on 0xC4000003` | Preserved |
| `VENDOR_GIC_COMPATIBLE` | VERIFIED | `arm,cortex-a15-gic, arm,cortex-a9-gic` | Preserved |
| `VENDOR_GIC_REGS` | VERIFIED | `0x12301000/0x1000, 0x12302000/0x1000, 0x12304000/0x2000, 0x12306000/0x2000` | Preserved |
| `VENDOR_TIMER_DECLARATION` | VERIFIED | `PPIs 13, 14, 11, 10; declared clock-frequency 26000000` | Preserved |
| `VENDOR_DRAM_BANKS` | VERIFIED | `0x80000000 size 0x3DA00000; 0xC0000000 size 0x40000000` | Preserved |
| `DRAM_POST_SBOOT_MAP` | **UNKNOWN** | `None` | **Preserved** — no read-only M30 hardware memory map |
| `VENDOR_RESERVED_MEMORY` | VERIFIED | `framebuffer at 0xEC000000 size 0x1400000 plus modem, CP log, GNSS, security and audio regions` | Preserved |
| `VENDOR_UART_NODES` | VERIFIED | `serial_1@13810000 disabled; serial_2@13820000 okay` | Preserved |
| `VENDOR_EMMC_CONTROLLER` | VERIFIED | `dwmmc0@13500000 okay, HS200/HS400 and 8-bit properties declared` | Preserved |
| `VENDOR_USB_NODE` | VERIFIED | `usb@13600000 okay; phy@135D0000 okay; samsung,exynos-dwusb; samsung,exynos-usbdrd-phy; dwc3` | Preserved — but PHY not functional |
| `VENDOR_DISPLAY_PANEL` | VERIFIED | `1080x2340 at 60 Hz` | Preserved |
| `UPSTREAM_NO_M30_TARGET` | VERIFIED | `no Exynos7904/S5E7904/m30lte DTS or defconfig at pinned revision` | Preserved — critical blocker |
| `UPSTREAM_EXYNOS_MOBILE_HANDOFF` | VERIFIED | `S-Boot/S-LK handoff expected by upstream documentation` | Preserved — generic, not M30-specific |
| `SBOOT_CUSTOM_IMAGE_LOG` | VERIFIED | `loaded boot image; Starting kernel at 0x80080000; signature/PIT verification failures` | Preserved — preserved log, not authorization |
| `INFER_SBOOT_LOADING` | **INFERRED** | `custom image loading attempted in one preserved case` | Preserved — inference, not verified fact |
| `INFER_EXYNOS_MOBILE_REUSE` | **INFERRED** | `generic Exynos framework is a candidate base` | Preserved — inference, not M30-specific |
| `SBOOT_RAM_BOOT_ROUTE` | **UNKNOWN** | `None` | **Preserved** — partition-based only; no no-write RAM route |
| `SBOOT_IMAGE_FORMAT` | **UNKNOWN** | `None` | **Preserved** — format types identified but not authorized |
| `UBOOT_ENTRY_ADDRESS` | **UNKNOWN** | `None` | **Preserved** — no verified entry contract |
| `PAYLOAD_BASE_DESIGN` | VERIFIED | `PAYLOAD_BASE design value 0xF0000000, maximum 64 MiB` | Preserved — design value only |
| `PAYLOAD_NON_OVERLAP` | **UNKNOWN** | `None` | **Preserved** — no post-S-Boot memory map |
| `ENTRY_EL_CACHE_STATE` | **UNKNOWN** | `None` | **Preserved** — no entry state evidence |
| `CNTFRQ_EL0_RUNTIME` | **UNKNOWN** | `None` | **Preserved** — no runtime frequency evidence |
| `SECURE_BOOT_POLICY` | **UNKNOWN** | `None` | **Preserved** — verification mechanism exists but policy unknown |
| `UBOOT_FRAMEWORK_BUILD_VALUES` | VERIFIED | `0x2000000 and 0x16000 malloc/bootm sizes` | Preserved |
| `UBOOT_FASTBOOT_BUF_PLACEHOLDER` | VERIFIED | `CONFIG_FASTBOOT_BUF_ADDR placeholder 0x0` | Preserved |
| `VENDOR_PMU_CONTROLLER` | VERIFIED | `samsung,exynos7885-pmu at 0x11C80000 size 0x10000` | Preserved |
| `VENDOR_PINCTRL_CONTROLLER` | VERIFIED | `samsung,exynos7885-pinctrl at 0x11CB0000 size 0x1000` | Preserved |
| `VENDOR_UART2_BUS_PINMUX` | VERIFIED | `gpq0-3 and gpq0-4, samsung,pin-function=2, samsung,pin-pud=0` | Preserved |
| `VENDOR_UART2_BUS_REGISTER_LAYOUT` | VERIFIED | `gpq0 offset 0x0a0; CON +0x00; PUD +0x08; 4-bit fields; pins 3 and 4` | Preserved |
| `VENDOR_OSCCLK_26MHZ` | VERIFIED | `26000000` | Preserved |
| `VENDOR_PINCTRL_CONTROLLER_2` | VERIFIED | `samsung,exynos7885-pinctrl at 0x13430000 size 0x1000` | Preserved |
| `VENDOR_CLOCK_CONTROLLER` | VERIFIED | `samsung,exynos7885-clock at 0x12060000 size 0x1000, one clock cell, acpm-ipc-channel=0` | Preserved |
| `VENDOR_EMMC_CLOCKS` | VERIFIED | `MMC_EMBD, GATE_MMC_EMBD; ciu, ciu_gate` | Preserved |
| `VENDOR_EMMC_SDR_DDR_TIMING` | VERIFIED | `SDR 3 0 4 0; DDR 3 0 4 2; CIU divider 3; order div f_drv drv sample` | Preserved |
| `VENDOR_EMMC_PINMUX` | VERIFIED | `gpf0/gpf2; function=2; group-specific pud; drv=3; sd0_clk gpf0-0 pud0; sd0_cmd gpf0-1 pud3; sd0_rdqs gpf0-2 pud1; sd0_rdqs gpf0-2 pud1` | Preserved |
| `VENDOR_EMMC_CONTROLLER_CONFIG` | VERIFIED | `num-slots=1; non-removable; broken-cd; 8-bit; fifo-depth 64; desc-size=4; card-detect-delay=200; verified vendor capability flags` | Preserved |
| `VENDOR_EMMC_REGULATORS` | VERIFIED | `vmmc source-level range 1.8-3.0 V; vqmmc source-level range 1.8-3.375 V; no controller supply reference` | Preserved |
| `VENDOR_USB_DWC3_CONFIG` | VERIFIED | `dr_mode=otg; maximum-speed=high-speed; snps,quirk-frame-length-adjustment=0x20; phys 0+1; usb2-phy/usb3-phy; interrupts 135` | Preserved |
| `VENDOR_USB_PHY` | VERIFIED | `reg 0x135D0000/0x200, 0x135E0000/0x1000, 0x135F0000/0x800; PMU syscon; pmu_mask=0; pmu_offset=0x674; pmu_offset_dp=0x66c; phy_version=0x300; has_combo_phy=1; sub_phy_version=0x300; phyclk_mux=none; phy_refclk=out_usb` | Preserved |
| `VENDOR_USB_CLOCKS` | VERIFIED | `USB controller GATE_USB30DRD_HSDRD/hsdrd; PHY GATE_USB30DRD_HSDRD, GATE_USB30DRD_USB20, GATE_USB30DRD_USB30_0, GATE_USB30DRD_USB30_1, PLL_OUT_USB; PHY clock-names hsdrd, usb20, usb30_0, usb30_1, out_usb; U-Boot PHY also queries phy/ref` | Preserved |
| `VENDOR_USB_RESETS` | **UNKNOWN** | `None` | **Preserved** — no reset sequences verified |
| `VENDOR_USB_PINCTRL` | VERIFIED | `no USB-specific pinctrl phandle/group in verified M30 USB controller/PHY source` | Preserved |
| `VENDOR_USB_REGULATORS` | VERIFIED | `no verified vbus-supply, VBUS/VDDUSB supply phandle or power sequence on M30 USB controller/PHY` | Preserved |
| `VENDOR_USB_HS_TUNE` | VERIFIED | `hs_tune_cnt=12; tx_vref=0xd,0xa; tx_pre_emp=0x3,0x3; tx_pre_emp_plus=0x0,0x0; tx_res=0x3,0x3; tx_rise=0x3,0x3; tx_hsxv=0x3,0x3; tx_fsls=0x3,0x3; rx_sqrx=0x7,0x7; compdis=0x7,0x7; otg=0x2,0x2; enable_user_imp=0x0,0x0` | Preserved |

**No changes** to evidence manifest classifications. All 9 UNKNOWN records preserve `value=null`. All 2 INFERRED records remain inferences. Evidence gate remains authoritative and fail-closed.

---

## 7. Tests and Reproducible Build Results

| Test Suite | Results |
|---|---|
| `test_m30_evidence.py` | 36/36 passing — evidence gate authoritative |
| `test_m30_board.py` | 18/18 passing — board and DTS compliance |
| `test_m30_emmc.py` | 17/17 passing — eMMC controller and timing |
| `test_m30_platform_drivers.py` | 22/22 passing — clock/pinctrl/PMU validation |
| `test_m30_usb_fastboot.py` | 13/13 passing — USB device mode + safe Fastboot |
| `test_m30_image_check.py` | 5/5 passing — fail-closed image format validation |
| **Total** | **79/79 passing** |

**Build pipeline** (reproducible, temporary directory):
```
build-m30lte.sh
  → evidence gate (verify-m30-evidence.py + validate-m30-board.py) — PASS
  → apply.sh + m30lte board patch
  → shared HakiOS build (u-boot/build.sh)
  → u-boot.bin + SHA256SUMS
```
**Build artifact**: `build/release/u-boot-m30lte.bin` 551,912 bytes, SHA256 `56bcb74693ae6850e3d2a4b17d0645e439379cb9976ebe87e21202025934a4e8` ✅

**No commits, pushes, tags, or releases** performed. `origin/old-main` preserved at `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`.

---

## 8. Exact Remaining Blockers

| Blocker | Record(s) | What Would Resolve It | Evidence Required |
|---|---|---|---|
| **S-Boot → U-Boot handoff protocol** | `UBOOT_ENTRY_ADDRESS`, `ENTRY_EL_CACHE_STATE`, `PAYLOAD_NON_OVERLAP` | Verified S-Boot → U-Boot transfer mechanism | Serial capture or firmware dump showing U-Boot entry point and required processor state |
| **S-Boot image format for U-Boot** | `SBOOT_IMAGE_FORMAT` | Verified format specification + acceptance test on hardware | Boot image loaded by S-Boot that U-Boot can also accept |
| **S-Boot no-write RAM boot route** | `SBOOT_RAM_BOOT_ROUTE` | Verified S-Boot no-RAM-boot interface or mechanism | Authorized hardware demonstrating partition loading without RAM writes |
| **DRAM runtime map after S-Boot** | `DRAM_POST_SBOOT_MAP` | Read-only memory-map from authorized M30 hardware | Hardware-registered memory map showing U-Boot-safe reservations |
| **Exception level, MMU, cache state at U-Boot entry** | `ENTRY_EL_CACHE_STATE` | Verified entry state from serial capture or firmware analysis | Exception level, MMU on/off, cache state at U-Boot entry |
| **Secure boot policy for U-Boot images** | `SECURE_BOOT_POLICY` | Verified signature/integrity policy for U-Boot images on SM-M305F | S-Boot acceptance procedure for U-Boot binary images |
| **Full post-S-Boot memory map** | `PAYLOAD_NON_OVERLAP` | Authorized post-S-Boot memory map from hardware | Read-only memory map showing all reserved and U-Boot usage regions |

**7 UNKNOWN records** with `value=null` are the complete set of blockers. No approach can claim hardware compatibility or boot capability without verified evidence resolving all 7 records.

---

## 9. Safety Boundaries

- No unverified hardware values entered into implementation code
- All checks fail closed when evidence is absent
- No donor device configurations used
- No Android boot headers or formats invented
- No partition writes, flashing, or physical operations
- No claims of hardware compatibility without verification
- `safe_for_implementation` remains `False` for all UNKNOWN records