# M30 S-Boot Kernel Handoff (Evidence Contract)

## Status
**NOT VERIFIED by real-firmware Ghidra run (CI input not configured).** The secure input pipeline and synthetic Ghidra smoke test are implemented, but no kernel-handoff evidence has been produced. See `M30_SBOOT_CI_INPUT.md`.

## Known anchors
- `Starting kernel` string present (0xedff8 region).
- Prior 0xffffff80* values were ASCII command-line strings (0xedda8/0xeddd8), **not** verified load/entry addresses.

## Required Ghidra-confirmed facts
- Function containing/leading to `Starting kernel` and its callers.
- Final indirect/direct branch instruction (`br`/`blr`/`eret`/other) and source register/value provenance.
- x0-x3/DTB pointer/register state at handoff (only if provable).
- EL/MMU/cache/DAIF state (likely UNKNOWN from static analysis; do not guess).

## Current conclusion
`UBOOT_ENTRY_ADDRESS` and `ENTRY_EL_CACHE_STATE` remain **UNKNOWN** (value null). No safe U-Boot RAM handoff established.
