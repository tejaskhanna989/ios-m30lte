# v96 — Cryptex cache forensics and verified 0432 fix

CI-only investigation; no device access, flash, reboot, or partition write.

## Exact cache evidence (CI run 46404313235)

Pinned rootfs `5f2e2aa6…699b5`, iOS 16.7.16 / 20H392. Both directories exist:
`/System/Library/Caches/com.apple.dyld` and
`/private/preboot/Cryptexes/OS/System/Library/Caches/com.apple.dyld`.
43 cache files parsed; mappings are `initProt=maxProt=5` (r-x) in both trees.

| function | VM address | cache | file offset | 16K page | within | bytes (16) |
|---|---|---|---|---|---|---|
| `LSCopyServerStore` (`__LSCopyServerStore`) | `0x181bf95d8` | `.01` | `0x1b9d5d8` | `0x1b9c000` | `0x15d8` | `eb2bb86de923016dfc6f02a9fa6703a9` |
| `__LSServerCleanEphemeralMobileContainersForFirstBoot` | `0x181cebfd4` | `.01` | `0x1c8ffd4` | `0x1c8c000` | `0x3fd4` | `ff4305d1fc6f10a9f85f11a9f65712a9` |
| `__ZL20_LSContextInitCommon…` | `0x181c896e4` | `.01` | `0x1c2d6e4` | `0x1c2c000` | `0x16e4` | `ff4306d1fc6f13a9fa6714a9f85f15a9` |

Static and Cryptex bytes are **identical** for all located functions (`bytes_equal=true`).
Cache `.01` SHA starts `5c9760038d878e4b`. The exact 0432 signature
`ff4305d1 fc6f10a9 f85f11a9` is present in the live pinned cache. Therefore the
original byte assumption was correct.

`restoreInactiveInstalls` and `performJournalRecovery` were not located by exact
ObjC selector names in the local-symbol table; their callers are proven in v91/v92
stacks but their exact bytes are **not** established here.

## Why 0432 failed (proven)

- First fix build, CI `46309491478`, kernel `9871f80c…`: linked kernel **contained**
  `M30 LSCLEANUP` (1 occurrence). The fix-up existed only in
  `vm_page_validate_cs_mapped_slow()`; the dyld-cache fast path
  (`vm_page_validate_cs_fast` success branch) replayed only 0425/IRT/0426 and
  **did not call** 0432. Zero runtime lines followed.
- Second fix build, CI `46360216735`, kernel `fc4b1498…`: linked kernel had
  **zero** `M30 LSCLEANUP` occurrences — the patch silently failed to affect the binary
  despite being recorded "applied". Zero runtime lines followed.
- Root cause: fix-up was on the wrong validation path, and a later patch revision
  was not compiled in. Not a byte mismatch.

## Minimal justified correction

Restored the compiled-safe 0432 body (page offset `0x1c8ff000`, in-page `0xfd4`,
matching the 4K VM page containing file offset `0x1c8ffd4`) and added the same
call to the fast-path replay after the existing fix-ups. Patch SHA-256
`111fdf56bfdf7ed9dbaa454ed65133cc8ce048d36d16c6a544bc39f0b3d69676`.
No AMFI/code-signing change; still strictly post-validation; bounded to one
page and one 12-byte signature.

CI kernel build `46406812176`: **GREEN**. Kernel
`968e1e29e86e66899bdfbaa11ad4d20a50fdd9b11eba16182d7f45222da60d62`;
linked kernel contains `M30 LSCLEANUP` exactly once. Packaging run
`46409889129`: **GREEN**. BOOT SHA-256
`82d6869553b0b1a33e6bee56bd4e161b6d571098c908953a3aa8cfefe5b266d3`.

No physical flash/reboot performed. The candidate is ready only for a separately
authorized BOOT-only test.

## Root-cause confidence

- Static/Cryptex byte identity: PROVEN.
- Original 0432 failure mechanism (wrong path + second build not linked): PROVEN.
- Corrected fix will fire at runtime: NOT PROVEN until physical test.
- LS dependency chain from v91/v92: PROVEN stacks; terminal owner unknown.

## Next experiment (requires authorization)

Authorized BOOT-only flash of `82d68695…5b266d3`, one reboot, pstore pull after
~6 min; primary evidence: presence of `M30 LSCLEANUP` and whether presents
advance beyond 4. No USERDATA/SYSTEM/RECOVERY write; backup preserved.
