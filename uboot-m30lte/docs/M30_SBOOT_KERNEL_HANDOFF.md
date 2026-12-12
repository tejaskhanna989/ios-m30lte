# M30 S-Boot Kernel Handoff

## Status (updated from real Ghidra runs 48993418581 / 48993685550 / 48993983355)
Real-firmware evidence now exists: hash-gated CI (Ghidra 11.2.1, AARCH64:LE:64:v8A,
BinaryLoader base 0x2000000) verified `programSha256` =
`f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb` (1972752 B),
matching the pinned manifest expectation. Evidence artifacts:
`m30-sboot-ghidra-evidence` from runs 48993418581, 48993685550, 48993983355.
Exporter: `uboot-m30lte/scripts/ghidra/ExportSbootEvidence.java`
(anchors, signatureFunctions, handoffWindow, anchorWindows,
cryptoConstantSites, cryptoSiteFunctions, bootFlowFunctions).

## Proven facts
- `Starting kernel` @0xedff8: zero direct xrefs (runtime string pool).
  Fallback anchor `BOOTING TIME` resolves: sites @0x6cbf4, 0x6cbfc inside
  sweep function **FUN_0206c8a0** (entry file-offset 0x6c8a0, body 3528 B,
  25 ret / 83 conditional branches over body).
- FUN_0206c8a0 direct callees include 0x6da54, 0x6e0c8, 0x6e1c0 (each
  called only from FUN_0206c8a0 within the exported 0x60000-0x72000
  cluster; 0x6e0c8 also from 0x703dc). Its tail contains an indirect
  `blr x3` @0x6d630 (args derived from `[x19+0x30] + w2 sign-extended`),
  followed by epilogue `ret` @0x6d64c -- a candidate kernel-entry-shaped
  indirect call, **not proven** to be the kernel jump.
- Logger-like target 0x69a78 has 1994 direct call sites (printf-like).
  `kernelStartCandidates` (printf-adjacent `br`/`blr` within 40 insns)
  are heuristic candidates only; none is proven to be the kernel jump.
- Indirect-control-flow totals (presence only): blr=739, br=74, ret=3105.

## Current conclusion
Final jump instruction, register provenance at handoff, and EL/MMU/cache
state remain **UNKNOWN** (value null). Donor-probe EL1/MMU-off entry is
consistent with the v68 stub's behaviour but is not S-Boot-binary proof.
Next: disassembly windows for callees 0x6da54 / 0x6e0c8 / 0x6e1c0.

