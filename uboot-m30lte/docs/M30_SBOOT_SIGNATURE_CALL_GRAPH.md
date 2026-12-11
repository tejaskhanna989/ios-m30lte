# M30 S-Boot Signature Call Graph (Evidence Contract)

## Status
**NOT VERIFIED by real-firmware Ghidra run (CI input not configured).** The secure input pipeline and synthetic Ghidra smoke test are implemented, but symbol/string presence is all that is known; executable call graph/enforcement is pending a real artifact. See `M30_SBOOT_CI_INPUT.md`.

## Known symbol/string anchors
| Symbol | sboot.bin string offset (prior) |
|---|---:|
| `Verify_Signature_With_Signingtype` | 0xe1c88 region |
| `pit_check_signature` | 0xe2290 |
| `pit_check_system_signature` | 0xe22e8 |

## Required Ghidra-confirmed facts
- Whether each symbol resolves to an executable function (entry offset) or only a string.
- Actual callers/xrefs and call order on boot/recovery paths.
- Arguments (image buffer/size/type) and return-value checks.
- Failure branches: do they block handoff or only log?
- Scope: boot.img / recovery.img / PIT / system / other.

## Safety rule
Do not claim signature enforcement or bypassability without instruction-level return-check evidence. No bypass/disable/weakening.

## Current conclusion
`SECURE_BOOT_POLICY` remains **UNKNOWN** (value null).
