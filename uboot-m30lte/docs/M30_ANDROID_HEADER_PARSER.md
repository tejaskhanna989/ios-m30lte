# M30 S-Boot Android Header Parser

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
- Anchors found with exact string offsets in this run: `ANDROID!`
  @0xee498, `boot.img` @0xee546, `recovery.img` @0xee506,
  `kernel size = 0x%x, ramdisk size = 0x%x` @0xee1a0,
  `Invalid DT LENGTH!` @0xee3c1, `loading boot image from %d..` @0xee17c.
- **Every required anchor has xrefCount = 0** under both the reference
  manager and the base-independent ADRP+ADD scan (anchorWindows
  siteCountTotal = 0 for ANDROID!, kernel-size, loading, Invalid-DT,
  boot.img, recovery.img, Starting-kernel-at). Only `BOOTING TIME`
  resolves (2 sites). Conclusion: parser strings are reached through a
  runtime string pool; direct-xref tracing of the header parser is
  impossible with this method. Header field offsets/checks actually
  executed by S-Boot remain **UNKNOWN**.
- Byte-level image comparison (this investigation): proven v68 image
  (`fa3cdd88...`) vs current candidate headers differ only in
  `kernel_size` and the packer SHA1(kernel) field at header offset 1600
  (now reproduced in our packager, commit a8e3bc26). Entry stub
  (first 0x60 bytes) is semantically identical to v68; payload offset
  +0x20000 identical. Remaining candidate-vs-v68 differences that could
  affect S-Boot: kernel_size (19,989,248 vs 16,311,232; stock 19,489,392
  loads fine) and opaque kernel-slot contents.

## Current conclusion
`SBOOT_IMAGE_FORMAT` remains **UNKNOWN** (value null) at instruction
level. Next: xref-to-crypto-table scan + handoff-callee windows
(linked from the signature/handoff docs) to identify the executed
parser/verifier functions by their callees rather than their strings.

## Update (run 48998646243)
Upward tracing (FUN_020a1524 / FUN_0209ffa4 / FUN_020a1d30 deep-exported)
shows PIT/boot-device handling and ops callbacks only; no image/header
parsing code referencing ANDROID!/kernel-size strings was reached (both
remain zero-xref). The executed Android-header parser is still
**UNKNOWN**; it is not in the FUN_0209fc18 upward chain examined so far.
Manifest fields SBOOT_IMAGE_FORMAT, SECURE_BOOT_POLICY,
UBOOT_ENTRY_ADDRESS, ENTRY_EL_CACHE_STATE remain UNKNOWN/null.
