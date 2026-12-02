# v107 — block ID 0x40 and SupportedFrameInfo: pinned-binary trace

Host/CI only. No device access, patch, rebuild or partition write. All inputs are
from CI run `46474889131`; disassembly with `llvm-objdump 23.1.5 --macho
--symbolize-operands --demangle`. Raw disassembly, address map, hashes and stub
maps are preserved in `validation/physical-boot-test/20261201-v107-iomfb-trace/`.

## 1. Verified binaries

Root `5f2e2aa6…699b5`. IOMobileFramebuffer SHA
`8064962763d0c55966b2ffcc03a0baef41dd80051f2a040ab7757aae11c9ba45`, UUID
`afd11f8e008f3276bd72c0e0d96cffa6`; backboardd SHA
`7aa6f8bf5ea2c3634fb8c8916a4e9c3c84508de78eccf57ca65c1ae4f676267c`, UUID
`70b72340737a39738b474e9970f4ecb9`; QuartzCore SHA
`b136667d82490fcd9868ec96941b3397d61b03bbe58efce23ac8ec0df6ce7d0c`, UUID
`9e40b2eb260c3af1ae45a1a551a8c1b9`; CoreBrightness and libEDR hashes/UUIDs in
v106. All LC_BUILD_VERSION iOS 2 / min 16.7.0 / SDK 16.7.3.

## 2. Exact GetBlock implementation and block ID 0x40

- Public `_IOMobileFramebufferGetBlock` `0x1af2258a0` is a vtable thunk: it loads
  the function pointer at object offset `0x8d8` and branches to it. No logic.
- `_kern_GetBlock` `0x1af224cac` builds a scalar array: `scalar[0] = w1` (block
  ID, stored unmodified at `[x22]`), `scalar[1] = w5` (byte offset at `[x22,#8]`).
  It calls `IOConnectCallMethod(0x4f)` at `0x1af224dcc`, then advances the offset
  by `0x1000` and loops while `offset < requested size && ret == 0`.
- Therefore block ID `0x40` is **opaque to the pinned client**; it is passed
  verbatim in scalar[0]. No enum, table, name, or validation for ID 0x40 exists
  in IOMobileFramebuffer, QuartzCore, CoreBrightness or libEDR. **Its semantic
  meaning is unresolved** and is not invented here.

Captured call: `sel=79 in=2/0 s0=0x40 s1=0x0 out=0/40`. Requested size 40 < 0x1000,
so `_kern_GetBlock` issues exactly one call, receives `kIOReturnSuccess`, and
exits the loop. **Structurally the one-chunk 40-byte response is sufficient**
(no second chunk, no wait, no retry). Semantically it is **incomplete/unknown**:
our kernel zeroes the 40-byte structure output, and the pinned client does not
validate or interpret the bytes here. Return handling is success-only; no branch
from this call can spin indefinitely.

Imported GetBlock stubs mapped exactly: libEDR `0x1bef7f844`, CoreBrightness
`0x1af13b0a8`, QuartzCore `0x1885518c4`. This extracted standalone backboardd
imports only `IOMobileFramebufferOpen`/`SetDebugFlags`; its sel79 traffic comes
from linked libraries. Direct `bl` sites to the GetBlock stub were **not found**
in the extracted `__TEXT` of those four binaries; the call is most likely via a
chained-fixup function pointer not resolved by this tool. Caller identity beyond
"backboardd process" is therefore **unresolved**, not guessed.

## 3. SupportedFrameInfo

- Public `_IOMobileFramebufferSupportedFrameInfo` `0x1af226350` returns a cached
  CFDictionary from object offset `0x5f0` when the key at `0x8f8` is initialized,
  else NULL; the cache builder `0x1af226384` uses 0xaa pattern init.
- `_kern_SupportedFrameInfo` `0x1af227c60` issues `IOConnectCallMethod(0x4a)` with
  one scalar info type, one scalar output (count), a 64-byte structure output,
  and stores the returned scalar count at `[x19]`. It returns the IOKit code.
- Our kernel returns `kIOReturnSuccess` with the scalar output zeroed and the
  64-byte structure zeroed => caller sees **count 0** and success.
- QuartzCore `frame_info_callback` `0x1882bc6d4` takes the dictionary from caller
  (`x3`), calls `IOMFBDisplay::collect_frame_info` at `0x1882bc74c` with the
  frame-info count (`x24`) and dictionary, then reads dictionary keys via
  `_CA_CFDictionaryGetInt64`. It tolerates a NULL/empty result (early `cbz x25,
  0x1882bd98c`), i.e. **empty enumeration is a tolerated path**, not a proven
  initialization failure. No indefinite wait or fatal branch was found in the
  captured return path.
- No `sel 74` ABI record survives in this ring (the capture begins after early
  startup; v67 had `sel 74 in 1/0 out 1/64`). What count 0 means to the caller on
  this specific boot remains **unresolved**.

## 4. Downstream branches that could stop composition

None proven. Exact facts: GetBlock count loop is bounded by requested size;
SupportedFrameInfo zero count is tolerated by QuartzCore's callback; the v68
kernel returns success for both and zero-fills outputs. Hypotheses (not facts):
a zeroed 40-byte block or empty frame-info dictionary could make a client choose
a fallback that stops issuing SwapEnd. No such branch is demonstrated by the
pinned disassembly, so neither is established as a cause.

## 5. Conclusion and smallest next experiment

Neither block ID `0x40` nor empty SupportedFrameInfo is the strongest supported
explanation. Both are **structurally valid, semantically unresolved**, and no
waiting/fatal branch is proven. Strongest supported explanation remains the v106
producer-side stall: backboardd stopped submitting SwapEnd after the fifth swap
for a reason outside the framebuffer.

Smallest evidence-supported experiment (host only): decode the dyld chained
fixups of the pinned QuartzCore/CoreBrightness/libEDR to recover the actual
function-pointer target and caller of `_IOMobileFramebufferGetBlock`, then
disassemble that one caller to see whether it uses block ID 0x40 in a branch that
gates further composition. This is read-only and does not require a boot or a
kernel patch. If no such branch exists, retire both hypotheses.

## 6. Preservation

`validation/physical-boot-test/20261201-v107-iomfb-trace/` contains the five
`.disasm.txt` files, `address-map.json`, `*.stubs.json`, pinned hashes, and
`SHA256SUMS`; `tools/macho_stub_map.py` is the stub mapper (corrected indirect
symbol offset). No original evidence was modified.
