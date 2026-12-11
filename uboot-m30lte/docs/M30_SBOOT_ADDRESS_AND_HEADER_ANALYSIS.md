# M30 S-Boot Address and Header Analysis

## Scope

Independent verification of the previously reported kernel/ramdisk addresses and the claimed boot-image header field origin. Analysis is static, offline, and based on the verified `sboot.bin` (SHA-256 `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`).

## Key finding (corrects prior claim)

**The previously reported 64-bit values `0xffffff80f8e00000` (kernel) and `0xffffff80fa000000` (ramdisk) are NOT Android boot-image header load-address fields, and the prior claim that they come from legacy header offsets `0x0C/0x14` is incorrect/unsupported.**

### Why the prior claim is wrong

- Legacy Android boot image header (`ANDROID!`) uses 32-bit fields: `kernel_addr` at offset `0x0C` (4 bytes) and `ramdisk_addr` at offset `0x14` (4 bytes). A 32-bit field cannot encode `0xffffff80f8e00000`.
- The two 64-bit values appear in `sboot.bin` only as **ASCII strings** inside command-line/build strings, not as 8-byte immediates or parsed header words:
  - `"0xffffff80f8e00000"` string at file offset `0xedda8` (context: `... reserve-fimc=%s ........ 0xffffff80fa000000 ...`)
  - `"0xffffff80fa000000"` string at file offset `0xeddd8`
- No 8-byte little-endian occurrence of either value was found. The 4-byte low32 of `0xffffff80f8e00000` (`0xf8e00000`) was not found as a raw word; `0xfa000000` appears only as a string byte sequence.

### What these strings actually are

They are embedded command-line/default address strings (diagnostic/configuration text) in the S-Boot string table, adjacent to `androidboot.verifiedbootstate=`, `bcm_setup=`, `reserve-fimc=`, and `firmware_class.path=`. This is **not** proof of a parsed boot-header load address, not proof of an S-Boot-to-U-Boot entry contract, and not proof of a safe runtime load address for U-Boot.

## Android boot-image handling evidence (what is actually supported)

| Evidence | File offset | Status |
|---|---|---|
| `ANDROID!` magic string present | `0xee498` | VERIFIED (string exists) |
| `boot.img` / `recovery.img` strings | `0xee546` / `0xee506` | VERIFIED (strings exist) |
| `Invalid DT LENGTH!` / DTB-related strings | `0xee39a` (and others) | VERIFIED (strings exist) |
| `kernel`/`ramdisk` size/validation strings (e.g. `kernel size = 0x%x, ramdisk size = 0x%x`) | `0xee3e8` region | VERIFIED (strings exist) |
| `Starting kernel` string | `0xedff8` | VERIFIED (string exists) |

**What is NOT proven by this pass:** the exact header version S-Boot accepts (v0/v1/v2/v3/v4/vendor), the exact field offsets/widths used by the parsing code, or the actual runtime kernel entry address. The string evidence confirms Android boot-image handling logic exists, but header-field extraction requires instruction-level tracing of the parser that references `ANDROID!`/size fields.

## Implications for evidence records

- `SBOOT_IMAGE_FORMAT`: remains **UNKNOWN** (value null). String evidence shows Android boot-image handling, but exact accepted format/version/field contract is not fully traced.
- `UBOOT_ENTRY_ADDRESS`: remains **UNKNOWN** (value null). No verified S-Boot-to-U-Boot entry address. The 0xffffff80* values are string artifacts, not entry contracts.
- `DRAM_POST_SBOOT_MAP` / `PAYLOAD_NON_OVERLAP`: remain **UNKNOWN** (value null).

## Limitations

- Static string/xref analysis only; no live execution. The parser code paths that consume the header were not fully decompiled in this pass.
- A Ghidra-backed decompilation of the function(s) referencing `0xee498` (`ANDROID!`) and the size-format strings is required to promote header-field facts to VERIFIED.
