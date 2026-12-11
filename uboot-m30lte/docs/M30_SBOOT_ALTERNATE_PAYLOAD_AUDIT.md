# M30 S-Boot Alternate Payload / Second-Stage Audit

## Status
**BOUNDED / NOT EXHAUSTIVE.** No alternate RAM-only U-Boot handoff established. The secure CI input path and synthetic Ghidra smoke test are implemented; a real-firmware audit remains blocked on configured input (`M30_SBOOT_CI_INPUT.md`).

## Scope examined (this repo pass)
- Static string anchors in `sboot.bin` (Android magic, boot/recovery, size/DTB, signature symbols, `Starting kernel`).
- AArch64 opcode-coherence scan (entry/control-flow plausibility).
- Address-string provenance for 0xffffff80* values (ASCII strings, not header fields).

## Scope to be examined by CI Ghidra run
- Full-image indirect control-flow counts (`blr`/`br`/`ret`) and xref-driven function graph around boot image load/verify/handoff.
- Callers of signature functions and any alternate image-loading paths.

## Findings
- No verified RAM-only U-Boot load/authenticate/entry path found.
- No proof of absence of alternate payload mechanisms; absence claim is out of scope.

## Current conclusion
`SBOOT_RAM_BOOT_ROUTE` and `PAYLOAD_NON_OVERLAP` remain **UNKNOWN** (value null).
