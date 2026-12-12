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

## Update (runs 48994348858 / 48994833023 / 48995117856)
Deep evidence (handoffCalleesDeep) for the BOOTING-TIME chain:
`FUN_0209fc18` --0x9fd58--> `FUN_020b08bc` (0xb08bc, 2364 B, **no**
indirect branches; callees 0xae778/0xae4dc/0xae5c8/0xaf9f0/0xae680 +
logger 0x69a78) --0xb1010--> `FUN_020aee44` (0xaee44, 2988 B; indirect
sites are ops-table `blr x2` with `w0=0x4e`, x2 loaded via `[x2+0x48]`
deref) --0xaf080--> `FUN_0206c8a0` --callees--> `FUN_0206e0c8`
(PIT-entry lookup: stride-0xa8 table search over base 0x23b8000+0x5d0),
`FUN_0206e1c0` (binary record parser assembling u32 fields from bytes
0x14-0x1f), `FUN_0206da54` (floating-point percentage helper: scvtf/
fmul/fdiv/fcvtzs vs threshold word -- not crypto, not a jump).
None of the traced indirect sites (`blr x2/x3` at 0x6c9ec, 0x6cc60,
0x6ccd8, 0x6cd74, 0x6cde0, 0x6d630, 0xaf488, 0xaf8d4, 0xaf944) has
kernel-entry-shaped provenance; all load the target from an ops struct.
**The actual kernel transfer instruction is still NOT located.**
Crypto-table xrefs remain zero under ADRP+ADD, ADRP+LDR (immediate and
register-offset), and MOVZ/MOVK scans; traced code uses GOT-indirection
(`adrp x0,0x2130000; ldr x0,[x0,#0xe70]`), the likely remaining form.
Reachability of hash/verify routines from the BOOT path: **UNKNOWN**.
Next: GOT-slot scan (u64 == table runtime address) + deep evidence for
0xae778/0xae4dc/0xae5c8/0xaf9f0 and FUN_0209fc18's other callees.

## Update (run 48996321032)
GOT-slot scan (`gotSlotXrefs`): **zero** u64 slots contain any SHA
table address (runtime `0x2000000+off` or raw offset forms). Indirect-
target provenance is now exported per site: every traced `blr` target
register is loaded by GOT double-deref (e.g. FUN_020aee44 @0xaf488:
`adrp x2,0x2132000; ldr x2,[x2,#0x48]; ldr x2,[x2]; blr x2`) -- ops-table
callbacks, not kernel entry. The single `br` in the deep set
(FUN_020af9f0 @0xafa84, `br x3`, provenance `add x3,x4,w3,SXTH #2`) is a
computed dispatch, not a kernel transfer. Deep callees 0xae778
(248B), 0xae4dc (120B), 0xae5c8 (184B), 0xaf9f0 (740B), 0x750f0 (208B),
0x751c0 (264B), 0x752c8 (184B) contain no kernel-jump-shaped branch.
Upward chain extended: FUN_0209fc18 callers are FUN_020a1524,
FUN_0209ffa4 (x2 sites), FUN_020a1d30. **Kernel transfer instruction
remains UNKNOWN.** Unresolved edges: (1) upward callers above
FUN_0209fc18, (2) PIC/GOT-relative crypto-table access (slots contain
no absolute pointers in the file image; consumers may compute table
addresses from a GOT base register), (3) untraced callees of
FUN_020b08bc/FUN_020aee44 outside the deep set.

## Update (run 48998646243)
Upward chain extended: FUN_0209fc18 callers are FUN_020a1524 (0xa1628),
FUN_0209ffa4 (0xa0114, 0xa01c0), FUN_020a1d30 (0xa21d4). Deep evidence:
FUN_020a1524 (312B; callees incl. 0x9fc18, 0x9ffa4; one ops-callback
blr x2 @0xa15e0, provenance `ldr x2,[x1,#0x190]`), FUN_0209ffa4 (620B;
callers incl. FUN_020a1524, FUN_0206654c x2, FUN_02068f5c, FUN_020a0210;
blr sites are struct-field/GOT callback loads), FUN_020a1d30 (2060B;
callers FUN_0206654c, FUN_020a253c; blr x0 sites load target from
`[x24+0x158]`/`[x24+0x160]` struct fields). FUN_0206654c is a common
caller of FUN_0209ffa4 and FUN_020a1d30 (dispatch-level convergence).
**No kernel-transfer-shaped branch exists in any traced function**;
every indirect target register's provenance is an ops-struct field or
GOT double-deref. The kernel load/jump must lie above FUN_0206654c /
FUN_020a1524 chain or in untraced callees -- still **UNKNOWN**.
Next: deep FUN_0206654c, FUN_020a1524's caller FUN_020a18e4, and
FUN_0209ffa4 callees 0x74660/0xa3c40/0xb1ed4.

## Update (run 48999445823)
Dispatcher FUN_0206654c (1976 B) deep-exported: callees include
FUN_020a18e4, FUN_0209ffa4, FUN_020a1d30, 0xb1ed4 and ~60 others;
its only indirect sites are GOT double-deref callbacks (`blr x0`
@0x66934 via GOT page 0x2130000+0xf28; `blr x2` @0x66ae4 via
0x2131000+0x48). **No direct callers exist in sweep references** --
FUN_0206654c is entered via a function-pointer/dispatch table, whose
location is the next unresolved edge. FUN_020a18e4 (1100 B) is called
only from FUN_0206654c @0x66680; FUN_02066da0 has no sweep callers;
FUN_020677b4 caller site @0x624cc lies outside any sweep function.
Remaining callees deep-exported (0x74660, 0xa3c40, 0xb1ed4, 0x9dbf4
cluster, 0xaeb38, 0xaecd0): all small helpers, no kernel-jump-shaped
indirect branch, no image parsing. Relative-GOT reconstruction over
slots 0x130000-0x140000: 1537 nonzero slots, **zero** matching any
interpretation (absolute runtime, size-relative, slot-relative to SHA
tables, raw-equals-table-offset) -- file-image GOT slots do not encode
table pointers under these models. **Kernel transfer remains UNKNOWN.**
Unresolved edges: (1) dispatch table invoking FUN_0206654c (and siblings
with no direct callers), (2) untraced dispatcher callees (0xa3b10,
0x86a2c, 0x9e680, 0xb4d6c, ...), (3) PIC-relative crypto consumption.

## Update (runs 49002048810 / 49002368962)
Dispatch-entry discovery (`pointerTableScan`, `entryRefScan`):
- **Zero** u64/u32 slots anywhere in the image contain the runtime
  (0x2000000+off) or raw-offset address of FUN_0206654c or FUN_02066da0.
- **Zero** computed-address references (ADRP+ADD, ADRP+LDR imm/reg,
  MOVZ/MOVK pairs, reference-manager) target either entry. Positive
  control: FUN_0209fc18 resolves 4 refs by the same scans.
- Preceding-bytes windows: FUN_0206654c is preceded by an unconditional
  branch away (`b 0x020b1d30` @0x66548); FUN_02066da0 by `ret` @0x66d9c.
  Neither is reached by fallthrough.
- Conclusion: these entry points are invoked through a **runtime-
  constructed pointer** (relocated dispatch table populated at load, or
  base+delta computation whose slot form was not among the searched
  interpretations). The dispatch-table owner is **UNKNOWN**; the exact
  unresolved edge is the relocation/population mechanism for that
  table. Deep-exported priority callees (0xa3b10, 0x86a2c, 0x9e680,
  0x9f3f4, 0xb4d6c, 0xb2af0) are small dispatcher helpers with no
  image parsing, allocation/copy, hash, or kernel-transfer shapes.
- Next: slot-relative GOT scan targeted at 0x6654c (value == target -
  slotRuntime under signed delta), and deep-export of FUN_0206654c's
  remaining ~55 callees prioritising bulk-copy-shaped helpers
  (0x7e800-family) and any `br` with kernel-entry provenance.

## Update (run 49006113846)
Slot-relative dispatch scan (`slotRelativeScan`): full-image byte scan
(1,972,752 B coverage, alignments 0-7, signed u32/u64, both
`target-slot` and `slot-target` deltas) -- **zero hits** for
FUN_0206654c and FUN_02066da0. Combined with zero absolute/raw pointer
slots, zero GOT table slots, and zero ADD/LDR/MOVIMM computed refs, no
static file-image encoding references these entries at all. Entry must
be runtime-constructed (relocated/populated dispatch table or
BL1-provided handoff structure); mechanism **UNKNOWN**.
Dispatcher callees deep-exported: 0x7e800 is a generic memcpy
(alignment prologue, byte/word loops, no callees) used pervasively --
no traced call connects it to a boot-image source/kernel destination,
so it is **not** classified as a kernel loader. Remaining callees are
tiny global setters (store x0 to 0x23de000/0x23d8000 slots), PMU MMIO
pokes (0x11c80820 region), and small init helpers. FUN_0206654c is an
early platform-init dispatcher. **Kernel transfer remains UNKNOWN**;
unresolved edges: (1) runtime dispatch-table population mechanism,
(2) untraced dispatcher callees beyond the priority set,
(3) PIC/GOT-relative crypto consumption.
