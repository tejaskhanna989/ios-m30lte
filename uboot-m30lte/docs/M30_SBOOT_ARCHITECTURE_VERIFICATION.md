# M30 S-Boot Architecture Verification

## Binary identity (independently verified)

| Property | Value |
|---|---|
| Source archive | `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip` (SHA-256 `a0da4c8fb3aa926a2f885f80199d66e1c7d6aba3cb41b11275e6e75e1e01bb92`) |
| Inner TAR.MD5 | `BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5` (SHA-256 `38726f9b8b4a9aab2f76ce9a01f35f142437e2b3f9db64d575b836a96ce9ed82`) |
| Compressed S-Boot | `sboot.bin.lz4` (1,081,687 bytes) |
| Uncompressed S-Boot | `sboot.bin` (1,972,752 bytes, SHA-256 `f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb`) |
| Container | Raw binary (no ELF/PE header) |
| Analysis method | Raw-byte instruction decoding (AArch64 patterns), string/xref inspection, Python structural scan |

## Architecture conclusion

**Conclusion: AArch64 (A64) raw boot binary. Confidence: HIGH.**

This corrects the earlier mixed ARM32/Thumb-2 classification. The earlier classification was caused by decoding raw bytes as 32-bit ARM/Thumb without validating control-flow coherence.

### Evidence

1. **Coherent AArch64 control-flow opcodes throughout the image (raw scan):**
   - `B/BL` (opcode class `0x14xxxxxx/0x94xxxxxx`): 5,596 B + 10,314 BL
   - `RET` (`0xD65F03C0`): 3,103
   - `CBZ/CBNZ/TBZ/TBNZ` class (`0x34-0x37xxxxxx`): 8,348
   - These counts are consistent with a real AArch64 executable image.

2. **Entry/early instructions decode as valid AArch64 (offset 0x0):**
   - `0x00000010: 0x14000002`  B +0x8 (AArch64 branch)
   - `0x00000018: 0x58000394`  LDR X20, literal
   - `0x0000001c: 0xB9400294`  LDR W20, [X20]
   - `0x00000020: 0xD2B00015`  MOVZ X21, #0x8000, LSL #16
   - `0x00000024: 0x6A15029F`  ANDS WZR, W20, W21
   - `0x0000004C: 0xB8004462`  STR W2, [X3], #4
   - `0x00000050: 0x17FFFFFD`  B loop

3. **ARM32/Thumb interpretation is not coherent:** the same bytes decoded as ARM32/Thumb yield nonsensical control flow and no plausible prologue/epilogue structure for a full bootloader image.

4. **Build strings do not determine architecture:** the `aarch64-linux-gnu-gcc` string is compiler metadata (also present in data strings); execution evidence comes from instruction decoding.

## Limitations

- Raw binary without symbols/ELF headers; function boundaries are inferred from prologues/returns and string xrefs.
- No Ghidra/radare2 runtime was invoked in this environment; conclusion is based on deterministic opcode-pattern evidence and manual AArch64 decoding of representative regions. A Ghidra AARCH64:LE:64 load would be the next independent confirmation.
- Mixed/secondary regions cannot be fully excluded, but the dominant executable region is AArch64.
