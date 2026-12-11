# M30 S-Boot Control-Flow Verification

## Method

Static offline analysis of `sboot.bin` (SHA-256 `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`). Evidence is taken from string locations, AArch64 instruction-pattern coherence, and control-flow-adjacent strings. Function-level call graph was **not** fully reconstructed in this pass (no symbol map / no full decompile).

## Confirmed string/control-flow anchors (VERIFIED as strings present)

| Anchor | File offset | Meaning (limited) |
|---|---|---|
| `ANDROID!` | `0xee498` | Android boot magic string present |
| `boot.img` / `recovery.img` | `0xee546` / `0xee506` | Boot/recovery image name strings present |
| `kernel size = 0x%x, ramdisk size = 0x%x` | `0xee3e8` region | Size-parsing/print path exists |
| `Invalid DTB length` / DTB error strings | `0xee39a` region | DTB size validation path exists |
| `Starting kernel` | `0xedff8` | Kernel handoff diagnostic string exists |
| `loading boot image from %d..` | `0xee17c` region | Partition/image load path exists |
| `pit_check_signature` / `pit_check_system_signature` | `0xe2290` / `0xe22e8` (string table region) | Signature-related symbols/strings present |
| `Verify_Signature_With_Signingtype` | `0xe1c88` (string table region) | Signature-related symbol/string present |

## What is verified vs not verified

### Verified (this pass)
- The binary contains Android boot-image handling strings (magic, size formatting, DTB validation, boot/recovery names, kernel handoff message).
- The binary contains signature/PIT-related function-name strings.
- The image is AArch64 code (see architecture verification), so control flow is AArch64.

### NOT verified (must not be claimed)
- The exact execution order of `Verify_Signature_With_Signingtype` → `pit_check_signature` → `pit_check_system_signature`. **String/symbol presence does not prove call order or reachability.**
- Whether signature checks gate every boot path or are bypassable on error paths.
- The exact bootmode source/register and full branch behavior (bootmode strings exist but the hardware source and compare/branch graph were not fully traced).
- The exact kernel entry register state (EL, MMU/caches, DAIF, SP) at handoff.
- That “no second-stage payload exists”. A negative claim requires bounded exhaustive analysis of entrypoints/vectors/indirect branches; this pass did not do that.

## Bootmode note

The strings `bootmode=2` and `bootmode=3` are present as constructed string data near `0xed5d9/0xed5e9` and indicate bootmode-dependent behavior. The actual source (eFUSE/PMIC/scratch reg) and full control-flow effect remain **UNKNOWN/UNVERIFIED** without instruction-level tracing of readers/comparers.

## Security/signature note

Signature-related strings exist, but this pass does **not** establish that verification is enforced for the exact path needed for an alternate/U-Boot payload, nor the accepted image format/signing contract. Therefore `SECURE_BOOT_POLICY` remains UNKNOWN (value null).

## Required next step for promotion to VERIFIED

Decompile/xref the functions referencing `ANDROID!` (`0xee498`), the size/DTB strings, and the three signature symbols in a Ghidra AArch64 project; extract actual call graph, argument flow, and return-value checks. Only then can order/enforcement be upgraded.
