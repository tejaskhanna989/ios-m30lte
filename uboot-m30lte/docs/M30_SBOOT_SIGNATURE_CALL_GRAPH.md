# M30 S-Boot Signature Call Graph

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
- String offsets (anchors found, xrefs = 0 for every required anchor,
  reference-manager and ADRP+ADD scan): `Verify_Signature_With_Signingtype`
  @0xe1c88, `pit_check_signature` @0xe2290, `pit_check_system_signature`
  @0xe22e8. The name region is a plain 16-byte-aligned string table
  (neighbours `read_bl1`, `ace_hash_sha_digest/init/update/fin...`);
  byte searches found **no** u32/u64 pointer entries equal to those name
  offsets (file-offset or base-relative form).
- `functionEvidence` for all three names: `found=false` (no FUNCTION
  symbol, no string-xref resolution). Callers/call order/return handling
  are therefore **UNKNOWN**, not merely unproven: these names are reached
  via the runtime string pool (all required anchors have zero direct
  xrefs), which the sweep+ADRP method cannot trace.
- Hash implementations exist: packed SHA-256 constants K0 @0xe7ca8,
  0x184bd0, 0x184cd4, 0x1a7be4, 0x1a7cec, 0x1b47c8; H0/H1 pairs
  @0x17ea2c, 0x1a22d4, 0x1a2a00, 0x1b3364; SHA-1 K0 @0x180dfc, 0x1a1f60.
  All hits are data tables (`containingFunction=null` in the sweep model).
- Device state: `verifiedbootstate=orange` (unlocked). The proven v68
  image carries **no** signature segment and booted to SpringBoard on
  this device, so a mandatory RSA-signature gate for BOOT is contradicted
  as a universal rule; a conditional/content gate is **UNKNOWN**.

## Current conclusion
`SECURE_BOOT_POLICY` remains **UNKNOWN** (value null). No bypass/disable
claim is made. Next evidence step: ADRP+ADD xref scan to the crypto
table addresses above to resolve hash-update routines and their callers,
plus disassembly of handoff callees (see M30_SBOOT_KERNEL_HANDOFF.md).

## Update (runs 48994348858 / 48994833023 / 48995117856)
Crypto-table xref scans (ADRP+ADD, ADRP+LDR immediate/register-offset,
MOVZ/MOVK chunk pairs) all return **zero** references to SHA-256 tables
@0xe7ca8, 0x17ea2c, 0x1a22d4, 0x1a2a00, 0x1b3364 and SHA-1 @0x180dfc,
0x1a1f60. Traced boot-cluster code accesses globals via GOT slots
(`adrp x0,0x2130000; ldr x0,[x0,#0xe70]`), so table consumers are
presumably reached through GOT entries holding runtime addresses --
a scan for u64 GOT values equal to 0x2000000+tableOffset is the next
exporter step. Signature-function resolution and BOOT-path
reachability of verification remain **UNKNOWN**; no enforcement or
bypass claim is made.

## Update (run 48996321032)
GOT-slot scan: no u64 slot in the file image contains any SHA-256/SHA-1
table address in runtime (`0x2000000+off`) or raw-offset form, and no
ADD/LDR/MOVIMM reference to the tables exists. Within the examined
BOOT-cluster path (FUN_0209fc18 -> FUN_020b08bc -> FUN_020aee44 ->
FUN_0206c8a0 and deep callees), **no crypto/verification routine is
proven reachable**; tables are presumably consumed via GOT-base-relative
(PIC) addressing that this file-image scan cannot resolve. Global
reachability remains **UNKNOWN** -- absence of file-image references is
not proof of runtime unreachability. `SECURE_BOOT_POLICY` stays null.

## Update (run 48998646243)
Page-level ADRP scan (`tablePageSites`): SHA-256 K page 0xe7000 has 96
ADRP sites, but sampled windows reference in-page string offsets
(#0x18, #0x68, error-path `mov w0,#-1`) -- the string-pool page, not the
K table at in-page offset 0xca8 (exact-offset refs remain zero under
ADD, LDR-imm, LDR-reg, and MOVZ/MOVK scans). H-table pages 0x1a2000 /
0x1b3000 and SHA-1 pages 0x180000 / 0x1a1000 have **zero** ADRP sites;
page 0x17e000 hits lie in swept data (nonsense instruction stream), not
code. GOT pages 0x2130000/1000/2000 have many ADRP sites (99/415/383)
but zero in-program pointer slots in their first page -- file-image GOT
slots do not contain absolute code/table pointers (runtime relocation
or offset-based entries). Conclusion unchanged and narrowed: **no
crypto consumer is proven reachable from the examined BOOT path, and
the packed-constant hits at 0x17e000+ are not proven to be tables
consumed by traced code.** Global reachability: **UNKNOWN**.

## Update (run 48999445823)
Relative-GOT reconstruction (`gotRelativeReconstruction`): 1537 nonzero
GOT-region slots scanned; **none** contains a SHA-256/SHA-1 table
address under absolute, size-relative, slot-relative, or raw-equals
interpretations, and none contains an in-program absolute pointer.
Combined with zero ADD/LDR/MOVIMM/page xrefs to the tables, **no crypto
consumer is proven reachable** from the traced BOOT path; global
reachability remains **UNKNOWN** because runtime relocation of GOT
contents cannot be reconstructed from the file image alone.
`SECURE_BOOT_POLICY` remains null/UNKNOWN.
