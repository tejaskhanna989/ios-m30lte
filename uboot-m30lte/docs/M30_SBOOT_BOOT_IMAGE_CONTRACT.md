# M30 S-Boot Boot Image Contract

## Binary Identification

| Property | Value |
|---|---|
| Source archive | `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip` |
| Original location | `~/Downloads/` (unmodified) |
| Inner TAR.MD5 file | `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5` |
| S-Boot binary | `sboot.bin.lz4` (inside TAR.MD5) |
| Uncompressed size | 1,972,752 bytes (1.9 MB) |
| Compression | lz4 |
| Architecture | **AArch64 (A64)** (corrected; prior ARM32/Thumb-2 claim was a decoding artifact) |
| Build date | 07:53:48, Sep 14 2018 |
| Build system | Moonstone with Linaro GCC `aarch64-linux-gnu-gcc` |
| Two build configurations | `Moonstone-OPR6-8830R1-1-g cd8680b...` and `Moonstone-OPM1-8516R1-2-g a495e0a...` |
| SHA-256 | `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb` |

---

## Android Boot Image Header Parsing

S-Boot parses the Android boot image header from the eMMC boot partition (mmcblk0p12). The header is read immediately after the boot sector and the following fields are extracted and validated:

### Header Layout (offsets from start of boot image)

| Offset | Size | Field | Validation |
|---|---|---|---|
| 0x00 | 8 bytes | **Magic** | Must be `"ANDROID!"` (8 bytes, ASCII). Checked first; failure → `"Could not do normal boot. (invalid magic)"` |
| 0x08 | 4 bytes | Kernel size | `kernel_size = 0x%x`; validated against overflow → `"Could not do normal boot. Ramdisk_size overflow!"` |
| 0x0C | 4 bytes | Kernel load addr (legacy v0/v1) | 32-bit field. Actual parsed runtime value NOT verified; prior 0xffffff80* claim incorrect (ASCII string artifact). |
| 0x10 | 4 bytes | Ramdisk size | `ramdisk_size = 0x%x`; range check → `"Could not do normal boot.(invalid ramdisk length)"` / `"Could not do normal boot.Invalid RAMDISK LENGTH!"` |
| 0x14 | 4 bytes | Ramdisk load addr (legacy v0/v1) | 32-bit field. Actual parsed runtime value NOT verified; prior 0xffffff80* claim incorrect. |
| 0x18 | 4 bytes | Tags address | Standard U-Boot tags address `0x07c00000` |
| 0x1C | 4 bytes | DTB size | `dt_size = 0x%x`; range check → `"Could not do normal boot.Invalid DT LENGTH!!"` |
| 0x20 | 4 bytes | DTB load address | From header; validated via `dt_size` |
| 0x24 | 4 bytes | CMD line size | `cmdline_size = 0x%x` |
| 0x28 | 1 byte | OS variant | Kernel compression type |
| 0x2C-0x3F | 4+ bytes | Reserve / empty | — |

### Parsing Control Flow (reconstructed from disassembly)

The parsing and validation sequence (in order) is:

1. **Read boot sector** from eMMC boot partition (boot or bootB)
   - Functions: `blk_bread_bootsector`, `emmc_bootpart_2_open`, `mmc_bwrite_bootsector_2`
   - Partition data: start block + block count from `blk_bootpart_open`/`blk_bootpart_close`

2. **Validate magic number** (`ANDROID!`)
   - If invalid → switch bootmode for recovery → error message `"Could not do normal boot. (invalid magic)"`

3. **Extract and validate kernel size**
   - `kernel_size = 0x%x`
   - Overflow check → `"Could not do normal boot. Ramdisk_size overflow!"`

4. **Extract and validate ramdisk size**
   - `ramdisk_size = 0x%x`
   - Range check → `"Could not do normal boot.(invalid ramdisk length)"` / `"Could not do normal boot.Invalid RAMDISK LENGTH!"`

5. **Extract and validate DTB size**
   - `dt_size = 0x%x`
   - Range check → `"Could not do normal boot.Invalid DT LENGTH!!"`

6. **Load kernel** at address parsed from header (exact field/version UNVERIFIED in this pass; prior 0xffffff80* claim incorrect).
   - `memcpy` or direct copy to destination

7. **Load ramdisk** at address parsed from header (UNVERIFIED).

8. **Load DTB at address** from header offset 0x20

9. **Pass command line** to kernel
   - `androidboot.dram_info=%02X,%02X,%02X,%s` from header/parsed env

10. **Signature verification** (3 levels, in order):
    a) `Verify_Signature_With_Signingtype()` at 0xe1c88
    b) `pit_check_signature()` at 0xe2290
    c) `pit_check_system_signature()` at 0xe22e8

11. **SEAndroid/TIMA MAGIC check**
    - `"[TIMA trusted boot]: SEAndroid MAGIC failure (boot.img)"` — does NOT prevent boot
    - Switches to normal boot mode

12. **Entry count check**
    - `max entry number` limit — if exceeded → boot failure

13. **Jump to kernel entry** (address NOT VERIFIED; prior 0xffffff80* claim incorrect).
    - Final message: `"Starting kernel"`

---

## Signature Verification Details

### Level 1: `Verify_Signature_With_Signingtype()` at offset 0xe1c88
- Validates image signature using signing type field in boot image header
- Writes string `"Verify_Signature_With_Signingtype"` as side effect (runtime string construction)
- If fails: sets `invalid sign flag`, switches bootmode for recovery
- **Confidence**: HIGH — function directly referenced; string found at computed offset

### Level 2: `pit_check_signature()` at offset 0xe2290
- PIT (Parameter Information Table) signature validation
- Validates partition table integrity
- Related functions: `pit_erase_all_parts` (0xe1c2c), `pit_get_bootpartid` (0xe1c34)
- If fails: boot failure path
- **Confidence**: HIGH — function directly referenced in code sequence

### Level 3: `pit_check_system_signature()` at offset 0xe22e8
- System-level signature verification
- Related: `update_image_status_auth`, `update_image_status_info`
- If fails: boot failure path
- **Confidence**: HIGH — function directly referenced

### Signature Failure Path (all levels)
1. Set invalid sign flag
2. Display: `"Set to bootmode as normal to update recovery"` 
3. Switch bootmode for recovery
4. Do NOT prevent boot entirely; allow retry in recovery mode

---

## DRAM Parameter Passing

- String `androidboot.dram_info=%02X,%02X,%02X,%s` at offset `0xed6d1` in sboot.bin
- Three hex bytes + string passed to kernel via command line
- Origin: vendor Exynos7904 DRAM configuration
- Used by kernel to configure memory controller
- **Not a U-Boot-safe DRAM map**; `DRAM_POST_SBOOT_MAP` remains UNKNOWN

---

## Kernel Handoff

| Property | Value |
|---|---|
| Entry address | UNKNOWN (not verified) |
| Final diagnostic | `"Starting kernel"` at offset `0xedff8` |
| Ramdisk address | UNKNOWN (not verified; prior `0xffffff80*` claim was an ASCII string artifact) |
| DTB address | From header offset 0x20 |
| Command line | `androidboot.dram_info=%02X,%02X,%02X,%s` |
| Entry count check | Maximum entry number limit |
| TIMA/SEAndroid check | Post-signature; failure does not prevent boot |
| No FDT overlay | Flat DTB passed directly; no vendor boot image observed |

---

## Bootmode Control Flow

| Bootmode | Meaning | Effect on flow |
|---|---|---|
| 2 | Download / recovery mode | Partition loading → validation → error/recovery path |
| 3 | Normal boot mode | Partition loading → validation → kernel entry |

- Bootmode determined from eFUSE or stored state at S-Boot entry
- Bootmode 3 flow leads to kernel handoff (entry address not verified)
- Bootmode 2 flow results in error/recovery; no handoff to secondary payload
- Runtime string construction: `'bootmode=2'` at offset `0xed5d9`, `'bootmode=3'` at offset `0xed5e9`

---

## What This Contract Does NOT Authorize

The following MUST NOT be assumed or implemented without verified evidence:

- Wrapping a raw U-Boot binary as an Android boot.img
- Using `0x80080000` as a U-Boot entry address (preserved log observation, not a contract)
- Assuming any 0xffffff80* value from sboot.bin strings is a U-Boot entry/load address (they are ASCII string artifacts)
- Assuming any RAM boot route exists beyond partition-based loading
- Inventing Android boot headers, addresses, signatures, or formats
- Using donor device configurations (Exynos7870, Exynos7885, etc.)
- Bypassing or weakening the 3-level signature verification