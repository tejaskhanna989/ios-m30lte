# v98 — safety audit of skipping LS first-boot cleanup

Decision: **NOT SAFE**. Do not flash candidate BOOT
`fa3cdd8801bf9bf77b31cde0f92ed1b038342b478cff97d0bc8b895063fe81e3`.

CI/host-only. No device access, flash, reboot, or partition write.

## Evidence base

- Exact bytes: CI `46412716380`, artifact `v97-ls-instruction-boundaries`
  (`static-windows.json`), 8 KiB windows at six VM addresses in subcache `.01`
  SHA-256 `5c9760038d878e4b45bea3b95ffb7b614c6daff1a73a498f6e196c83f2bb1563`.
- Exact symbol names: CI `46416998511`, artifact `v98-ls-call-targets`
  (`call-targets.json`), 272 call targets symbolicated from companion
  `51ccba451fc23f19aed047050bdf009a`.
- Exact PCs: pinned `20261129-lsd-lockdiag/symbolication.json` (v91/v92).
- Patch: `86e78e0d01bdbedf2331d2667da274f1da6d751567eed1a185586706d3babc38`;
  linked kernel `c69baecc94e2199f10871ef9a6be169b92b946d18aa62bbdcd2ddb75c9f8d1d6`
  (CI `46413613878`, `M30 LSCLEANUP` and marker each linked once).

## 1. What the skipped routine actually does

`__LSServerCleanEphemeralMobileContainersForFirstBoot` (VM `0x181cebfd4`, file
`0x1c8ffd4`) dispatches block `____LSServerCleanEphemeralMobileContainersForFirstBoot_block_invoke`
(VM `0x181cec178`..`0x181cecca0`). Exact call targets in that block:

| operation | exact symbol | VM of call site |
|---|---|---|
| idempotence guard | `__LSServerHasDoneFirstBootWork` (`0x181cececc`) | `0x181cec4e4`: `cmn x8,#1; b.ne 0x181cecc68` |
| container cleanup | `__LSContainerRemove` (`0x181c835f4`) | `0x181cec0f8` |
| alias resolution | `__LSAliasGetPath` (`0x181c3543c`) | `0x181cec1bc` |
| container migration | `_moveItemAtURLToURL` (`0x181cecf10`), `_setBackupAttributesForURL` (`0x181ced1a8`) | `0x181cec5c4`, `0x181cec620`, `0x181cec6a8` |
| prefs migration | `_objc_msgSend$historicalSecurePreferencesFileURL`, `$securePreferencesFileURL`, `$preferencesFileURL`, `$systemContainerURL`, `$userContainerURL` | `0x181cec634`..`0x181cec7a8` |
| restrictions marker | `_LSNoteFirstBootForRestrictions` (`0x181c41a18`) | `0x181ceca5c` |
| sentinel state | `__LSDatabaseSentinelGet`/`Increment`/`Decrement` (`0x181c8a6f8`/`76c`/`824`) | `0x181cecbc4`, `0x181cec130` |
| recovery state | `__LSDatabaseGetSyncInterrupted`, `__LSDatabaseClearSyncInterrupted`, `__LSDatabaseDeleteRecoveryFile` (`0x181c8a90c`/`9a0`, `0x181c878cc`) | `0x181cec91c`/`924`, `0x181cecbcc` |
| seeding/invariants | `_objc_msgSend$seedCryptexContentIfNeeded:`, `$createAndSeedLocalDatabase:`, `$createInstallJournalDirectoryIfRequired`, `$rebuildInstallIndexes` | `0x181cec9c4`, `0x181ceca54`, `0x181cecb24`, `0x181cecb58` |
| persistence | `__LSArmSaveTimer`, `__LSSaveImmediately`, `__LSDatabaseDeleteRecoveryFile` | `0x181cecbcc`, `0x181cec12c` |
| **service startup** | **`__LSDServiceStartAllServices` (`0x181caec44`)** | **`0x181cecb0c`** |
| **listener startup** | **`_objc_msgSend$beginListening` (`0x181da9ae0`)** | **`0x181cecb40`** |

The routine is guarded by `__LSServerHasDoneFirstBootWork`, i.e. it is
idempotent **only when entered**: the guard is inside the skipped body. It
establishes first-boot invariants (restrictions marker, sentinel, sync-interrupted
clear, recovery-file deletion), migrates containers/preferences, seeds the LS
database and cryptex content, creates the install-journal directory, rebuilds
install indexes — and is the sole caller of `beginListening` and
`__LSDServiceStartAllServices` on this path.

## 2. The deadlock is nested inside the skipped routine

Exact chain, all PCs from pinned symbols:

```
firstboot block +2508 (0x181cecb44, return from bl at 0x181cecb40)
  -> _objc_msgSend$beginListening
     -> ___43+[_LSInstallProgressService beginListening]_block_invoke (0x181d0a62c)
        -> bl _objc_msgSend$performJournalRecovery at 0x181d0a650
           -> -[_LSInstallProgressService performJournalRecovery] (0x181d10e50)
              -> bl 0x181d26e64 at 0x181d10ea4  == dispatch_sync
                 -> __dispatch_sync_f_slow +140  (v91 blocked PC)
  -> -[_LSInstallProgressService restoreInactiveInstalls] (0x181d0ab84)
     -> bl 0x181d26d80 at 0x181d0abf8 == dispatch_group_wait
        -> __dispatch_group_wait_slow +52
```

`performJournalRecovery`'s block (`___51-...performJournalRecovery]_block_invoke`,
`0x181d10ee4`) calls `loadJournalledNotificationsFromDisk`,
`dispatchJournalledNotificationsToConnectedClients`, and sets the recovery flags.
These are the side effects that would be lost.

Therefore the patch does not remove a cleanup step — it removes the entire
routine **including the only listener/serving startup on this path**. SpringBoard
is blocked in `LSCopyServerStore` -> `NSXPCConnection _sendInvocation` ->
`__dispatch_mach_send_and_wait_for_reply` waiting for lsd's server store. If lsd
never calls `beginListening` / `__LSDServiceStartAllServices`, there is no server
to answer that XPC. This removes the deadlock by removing the responder; it
cannot produce a lockscreen and will likely hang earlier.

## 3. Audit of the v97 patch itself

| check | result |
|---|---|
| probe `ff 43 05 d1` matches exact entry | PASS — `0x181cebfd4` = `ff4305d1` (`sub sp,sp,#0x150`) |
| probe unique in dumped region | PASS — 8192-byte window from entry contains it exactly once |
| `ret` (`c0035fd6`) ABI-valid at entry | PASS — returns before the prologue creates a stack frame; x0 preserved |
| both validation paths call fix-up | PASS — slow path and fast replay both contain the call |
| AMFI / code-signing unchanged | PASS — fix-up runs after validation; r-x `initProt=maxProt=5` |
| bounded to one page/one signature | **FAIL** — see below |
| page/offset arithmetic | **FAIL — patch can never fire** |

**Concrete implementation defect.** Entry file offset is `0x1c8ffd4`.
`PAGE_SHIFT_CONST = 12` (4 KiB) is confirmed in
`xnu/osfmk/mach/arm/vm_param.h:60` of the build tree, so the 4 KiB page is
`0x1c8f000` and the in-page offset is `0xfd4`. The patch instead gates on
`page_offset == 0x1c8ff000` and writes at `page_offset + 0xfd4 =
0x1c8fffd4` — a different page, `0x1000` too high. (Under 16 KiB it would be
`0x1c8c000`/`0x3fd4`.) The gate can never match the real mapping. Hence the
candidate BOOT is inert: it can produce no `M30 LSCLEANUP` line and changes no
code. This is a third, independent reason not to test it.

Call-site count: `bl 0x181cebfd4` occurs once (three disassembly windows overlap
the same call at VM `0x181ced398`, in the `__LSServerMain` region) — confirming
the routine is a single, non-redundant startup path.

## 4. Decision

**NOT SAFE.** Required properties all fail:

- Skipping removes required side effects (first-boot marker, sentinel,
  sync-interrupted/recovery-file handling, container/prefs migration, cryptex and
  database seeding, journal-directory creation, index rebuild).
- Skipping removes the only `beginListening` / `StartAllServices` call on this
  path, so lsd cannot serve SpringBoard's `LSCopyServerStore` XPC.
- Stale journals and incomplete installs would persist (journal recovery and
  `restoreInactiveInstalls` never run).
- The patch is mechanically inert because of the wrong page gate.

No physical test is prepared or authorized. The original BOOT backup and the
complete USERDATA image remain untouched.

## 5. Smallest alternative that preserves side effects

Do not bypass the entry. Narrow the change to the single blocking edge while
keeping every side effect:

1. **Preferred:** patch only the synchronous dispatch in
   `-[_LSInstallProgressService performJournalRecovery]` at VM `0x181d10ea4`
   (file `0x1cb4ea4`) so the recovery block runs without blocking its caller.
   The block at `0x181d10ee4` (load + dispatch journalled notifications, set
   flags) must still execute.
2. **Alternative:** make the `beginListening` invocation at VM `0x181cecb40`
   (file `0x1c90b40`) asynchronous, preserving the whole cleanup and the call
   itself, only removing the synchronous nesting.

Both require exact symbolication of the libdispatch stubs currently rendered only
as `IdentityD0Ev+0x...` (the dispatch routines at `0x181d26d80`, `0x181d26e64`,
`0x181d26d2c`, `0x181d26e88`) before any byte-level change is justified. No such
symbolication has been produced, so no patch is proposed now.

## 6. One next experiment (host/CI only)

Symbolicate the exact dispatch stub targets `0x181d26d80`, `0x181d26e64`,
`0x181d26d2c`, `0x181d26e88`, `0x181d26d14` from the pinned companion symbols
and disassemble the `performJournalRecovery` and `restoreInactiveInstalls` blocks.
This determines whether a non-blocking transformation preserves the recovery side
effects. Only then would a corrected, narrowed patch be justified. No physical
action until such a patch is built, linked, and byte-verified in CI.
