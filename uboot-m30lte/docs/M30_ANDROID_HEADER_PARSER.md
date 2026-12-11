# M30 S-Boot Android Header Parser (Evidence Contract)

## Status
**NOT VERIFIED by real-firmware Ghidra run (CI input not configured).** The secure input pipeline and synthetic Ghidra smoke test are implemented, but they are not S-Boot evidence. Instruction-level parser proof is pending a real CI artifact. See `M30_SBOOT_CI_INPUT.md`.

## Prior static anchors (verified as strings present)
| Anchor | sboot.bin offset | Evidence |
|---|---:|---|
| `ANDROID!` | 0xee498 | string present |
| `boot.img` | 0xee546 | string present |
| `recovery.img` | 0xee506 | string present |
| `kernel size = 0x%x, ramdisk size = 0x%x` | 0xee3e8 region | string present |
| `Invalid DT LENGTH!` | 0xee39a region | string present |
| `loading boot image from %d..` | 0xee17c region | string present |

## Required Ghidra-confirmed facts (to promote)
- Function(s) referencing `ANDROID!` and size/DTB strings (entry offset, callers).
- Actual header field offsets/widths read by instructions (not assumed from generic Android spec).
- Magic/size/bounds checks and failure branches (return/value gating).
- Whether header is legacy v0/v1, v2+, vendor boot, or Samsung-specific.
- Actual kernel/ramdisk/DTB address derivation (confirm/correct prior 0xffffff80* string-artifact finding).

## Current conclusion
`SBOOT_IMAGE_FORMAT` remains **UNKNOWN** (value null). No safe U-Boot image-format contract established.
