# v97 — exact live LS implementations, instruction boundaries, and a safe bypass

CI/host-only investigation. No device access, flash, reboot, or partition write.

## 1. Exact cache identity and mappings (CI runs 46404313235, 46412716380)

Pinned rootfs `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5`
(iOS 16.7.16 / 20H392). Symbols companion UUID `51ccba451fc23f19aed047050bdf009a`,
SHA-256 `e763b0eadab7aaa283e3075fc4ebcd9e824d35c834101e4dd99554265126b308`.
Main cache SHA-256 `76874e8375252ee643011ff8063f0cce12355f05cf5f9897a34e5679667a65aa`.
Subcache `.01` SHA-256 `5c9760038d878e4b45bea3b95ffb7b614c6daff1a73a498f6e196c83f2bb1563`.
Static and Cryptex copies of every located function are byte-identical (`bytes_equal=true`).

Both cache trees exist in the pinned image:
`/System/Library/Caches/com.apple.dyld` and
`/private/preboot/Cryptexes/OS/System/Library/Caches/com.apple.dyld`.
Mapping for `.01`: `vmaddr 0x18005c000`, `vmsize 0x6d1c000`, `fileoff 0x0`,
`initProt = maxProt = 5` (r-x). Therefore `fileoff = vmaddr - 0x18005c000`.

| function | VM address | file offset | 4K page / within | first 16 bytes |
|---|---|---|---|---|
| `__LSServerCleanEphemeralMobileContainersForFirstBoot` | `0x181cebfd4` | `0x1c8ffd4` | `0x1c8ff000` / `0xfd4` | `ff4305d1fc6f10a9f85f11a9f65712a9` |
| `____LSServerCleanEphemeralMobileContainersForFirstBoot_block_invoke` | `0x181cec178` | `0x1c90178` | `0x1c901000` / `0x178` | dumped, CI run 46412716380 |
| `-[_LSInstallProgressService performJournalRecovery]` | `0x181d10e50` | `0x1cb4e50` | `0x1cb4e000` / `0xe50` | dumped, CI run 46412716380 |
| `-[_LSInstallProgressService restoreInactiveInstalls]` | `0x181d0ab84` | `0x1caeb84` | `0x1caeb000` / `0xb84` | dumped, CI run 46412716380 |
| `___43+[_LSInstallProgressService beginListening]_block_invoke` | `0x181d0a62c` | `0x1cae62c` | `0x1cae6000` / `0x62c` | dumped, CI run 46412716380 |
| `__LSCopyServerStore` | `0x181bf95d8` | `0x1b9d5d8` | `0x1b9d000` / `0x5d8` | `eb2bb86de923016dfc6f02a9fa6703a9` |

Exact byte windows (8 KiB each, all six addresses, static cache) are preserved in
CI artifact `v97-ls-instruction-boundaries` of run `46412716380`
(`static-windows.json`, SHA available in that run).

## 2. Exact instruction boundaries and control flow

Disassembly of the entry bytes of
`__LSServerCleanEphemeralMobileContainersForFirstBoot` at `0x181cebfd4`:

```
181cebfd4: ff4305d1  sub   sp, sp, #0x150
181cebfd8: a9106ffc  stp   x28, x27, [sp, #256]
181cebfdc: a9115ff8  stp   x24, x23, [sp, #272]
181cebfe8: a9147bfd  stp   x29, x30, [sp, #320]   (later in the same prologue)
```

**The 12 bytes targeted by the previous 0432 are the function prologue.** NOPing
them removes stack allocation and callee-saved/x29-x30 saves while the rest of
the body still writes to `[sp, #...]`. That is stack corruption, not suppression.
The v96 patch SHA `111fdf56…d69676` is therefore withdrawn.

The actual deadlock path, with exact PCs from the pinned v91 symbolication:

```
__LSServerCleanEphemeralMobileContainersForFirstBoot_block_invoke +2508 (0x181cecb44)
  -> (call at 0x181cecb40, bl 0x181da9ae0)
     -> ___43+[LSInstallProgressService beginListening]_block_invoke +40 (0x181d0a654)
        -> -[_LSInstallProgressService performJournalRecovery] +88 (0x181d10ea8)
           -> bl 0x181d26e64 at 0x181d10ea4  (dispatch_sync)
              -> __dispatch_sync_f_slow +140 -> wait
```

Independent wait in the same process:
`-[_LSInstallProgressService restoreInactiveInstalls] +120 (0x181d0abfc)`,
with `bl 0x181d26d80` at `0x181d0abf8` (`dispatch_group_wait`) ->
`__dispatch_group_wait_slow +52`.

SpringBoard (pid 27) side, proven:
`LSCopyServerStore` -> `___LAUNCH_SERVICES_IS_RESEEDING_ITS_DATABASE_AND_MAY_BLOCK__`
-> `NSXPCConnection _sendInvocation` -> `__dispatch_mach_send_and_wait_for_reply`
(synchronous XPC wait on lsd).

## 3. Why 0432 never fired

- First fix kernel, CI `46309491478`, SHA `9871f80c…59151f`: linked `M30 LSCLEANUP`
  once, but the call existed only in `vm_page_validate_cs_mapped_slow()`.
  `vm_page_validate_cs_mapped()` takes `vm_page_validate_cs_fast()`'s success branch
  for already-validated dyld-cache pages; that branch replayed only the 0425 class
  fix-up, IRT and 0426, and did **not** call 0432. Zero runtime lines followed.
- Second fix kernel, CI `46360216735`, SHA `fc4b1498…c046`: zero `M30 LSCLEANUP`
  occurrences in the linked kernel despite the patch being recorded "applied".
- Independently, even if either build had fired, the 12-byte prologue NOP was unsafe
  (section 2). Byte selection was correct; instruction selection was not.

## 4. Safe minimal correction

Generated from the clean `v68t-buildtree` `vm_fault.c`, patch SHA-256
`86e78e0d01bdbedf2331d2667da274f1da6d751567eed1a185586706d3babc38`.

- Keeps the compiled-safe form: one page (`0x1c8ff000`), one in-page offset (`0xfd4`).
- Probes exactly 4 bytes `ff 43 05 d1` (verified entry instruction) and replaces
  them with `c0 03 5f d6` (`ret`). The function returns before creating/using any
  stack frame, so no register or stack state is corrupted.
- Calls the fix-up in **both** validation paths: the slow path and the fast-path
  replay (after the existing 0425/IRT/0426 fix-ups).
- Bounded to one page, one signature, one application; no AMFI/code-signing change;
  no delay; no SpringBoard/UIKit patch.

CI kernel build `46413613878`: **GREEN**. Kernel SHA-256
`c69baecc94e2199f10871ef9a6be169b92b946d18aa62bbdcd2ddb75c9f8d1d6`;
`M30 LSCLEANUP` and `bypassed LS first-boot cleanup` each linked exactly once.
Packaging run `46415747354`: **GREEN**; BOOT SHA-256
`fa3cdd8801bf9bf77b31cde0f92ed1b038342b478cff97d0bc8b895063fe81e3`.

No flash or reboot performed.

## 5. Patchability assessment

- Pages are `r-x` (`initProt=maxProt=5`); the kernel hook writes to the *validated*
  page mapping after code-signing validation, not to a writable user mapping.
- That this hook reaches dyld-cache pages is empirically established by the 0425
  class-name fix-up (same fast-path replay) taking effect at runtime.
- Static and Cryptex bytes are identical, so the probed bytes are the live bytes.
- A runtime `ret` bypass is therefore technically possible and the application
  mechanism is verified in CI. Whether the *functional* effect (skipping first-boot
  ephemeral container cleanup on mutated USERDATA) is sufficient to reach the
  lockscreen is **not proven** and cannot be proven without a physical boot.

## 6. Dependency-chain classification

- **Proven call relationships:** first-boot cleanup block -> beginListening block
  -> `performJournalRecovery` -> `dispatch_sync`; SpringBoard -> synchronous LS
  server-store XPC -> lsd.
- **Proven waits:** `dispatch_sync_f_slow` +140; `dispatch_group_wait_slow` +52;
  `__dispatch_mach_send_and_wait_for_reply` +532; `__os_unfair_lock_lock_slow` +200.
- **Inferred edges:** journal recovery is the terminal blocker for LS seeding;
  mobileactivationd/activation-record participation.
- **Unknown:** the single terminal queue/lock owner; whether any other caller
  re-enters `beginListening` later in boot.

## 7. Decision and next experiment

A stack-safe, narrowly scoped patch is built and CI-validated; it is *not* declared
a fix until runtime evidence exists. Next experiment (requires separate
authorization): BOOT-only flash of
`fa3cdd8801bf9bf77b31cde0f92ed1b038342b478cff97d0bc8b895063fe81e3`, one reboot,
pstore pull after ~6 minutes. Primary evidence: `M30 LSCLEANUP` present, FB present
count advancing beyond 4, and a native lockscreen on the framebuffer. No
USERDATA/SYSTEM/RECOVERY write; original images and hashes preserved.
