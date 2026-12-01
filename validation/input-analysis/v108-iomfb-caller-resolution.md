# v108 — chained-fixup caller resolution: lead ruled out

Host/CI only. No device access, boot, patch or partition write. Evidence in
`validation/physical-boot-test/20261201-v108-iomfb-callers/` (hashes in
`SHA256SUMS`).

## 1. Fixup format — verified finding

The pinned extracted QuartzCore, CoreBrightness and libEDR Mach-O files **do not
contain `LC_DYLD_CHAINED_FIXUPS`**. They carry `LC_DYSYMTAB` with classic
indirect symbol tables (2658 / 720 / 290 entries respectively). Therefore the
v107 proposal to decode chained fixups in these binaries is not applicable: the
caller must be resolved from classic stubs / symbol pointers, not chained
pointers. This is an exact header fact, not an inference.

## 2. Classic indirect resolution

`tools/macho_indirect_map.py` and `tools/macho_stub_map.py` (preserved) map the
indirect symbol table. Exact GetBlock stubs:

| image | stub | other references |
|---|---|---|
| QuartzCore | `0x1885518c4` | `__objc_selrefs` at `0x1d5b727a0`, `0x1d5b74e18` |
| CoreBrightness | `0x1af13b0a8` | `__objc_selrefs` at `0x1d88b2ae8`, `0x1d88b3518` |
| libEDR | `0x1bef7f844` | none beyond stub |

SwapEnd stub in QuartzCore: `0x188551a80`; SupportedFrameInfo `0x188551a38`;
SwapBegin `0x188551a50`; SwapWait `0x188551b10`.

## 3. Caller search — no causal path

Full pinned `__TEXT,__text` disassembly (preserved gzip) was searched for:
- `bl` to any GetBlock stub — **0 hits** in all three images;
- `bl` to the public GetBlock `0x1af2258a0` / `_kern_GetBlock` `0x1af224cac` — 0 hits;
- `adrp`+`ldr` pairs loading the stubs' GOT slots (`0x1dace6a30`, `0x1dacbaa00`,
  `0x1daca7c70`) — 0 hits;
- `bl` to SwapEnd/SupportedFrameInfo stubs — 0 hits.

The stubs exist and are correctly bound to the import, but no code in these
extracted images references them in a recoverable way. The extracted Mach-O has
no chained fixups to recover a function-pointer caller. Consequently **block ID
`0x40` and its 40-byte response cannot be traced to a consumer**, and no branch
affecting composition or SwapEnd submission can be established. Per the decision
criteria, **this lead is unsupported and is ruled out**; no causal function,
branch or missing behavior is claimed. The meaning of block ID `0x40` remains
unresolved and was not invented.

## 4. Cross-check against v105 producer-side stall

The producer-side evidence is independent of this lead and unchanged:
`present #4 -> done #4 -> notify mask=0x0 done=4`, then heartbeats frozen at
`sw=5 pr=4 copied=40435200 skip=12 dirty=0`; the fifth SwapEnd is implied by
`sw=5` but its staging line is suppressed by the `fSwapCalls <= 4` cap; no sixth
SwapEnd follows. This remains the strongest supported boundary: backboardd
stopped issuing SwapEnd after the fifth submission for a reason outside the
framebuffer consumer. The failed GetBlock caller search neither supports nor
weakens that conclusion.

## 5. Next smallest experiment (host/CI, no device)

Resolve the dyld stub island / GOT binder directly in the pinned **shared
cache** (not the extracted dylibs) with `ipsw dyld stubs --a2s` and `a2f` for the
three GetBlock stub addresses, then disassemble the resolved caller. The earlier
CI `dyld-stubs.txt.gz` run OOM'd, so this needs one focused CI pass with a larger
runner. If it yields a caller, check whether block 0x40 gates composition; if
not, retire the lead permanently and continue from the producer path using the
existing `SWEET FB`/`M30 FB` records around the fifth SwapEnd.

## 6. Preservation

`validation/physical-boot-test/20261201-v108-iomfb-callers/` contains the two
mapper scripts, indirect maps, `indirect-map.log`, all five disassemblies
(gzip), the v107 address map and `SHA256SUMS`. No original evidence modified.
No patch, BOOT, USERDATA, SYSTEM or RECOVERY change.
