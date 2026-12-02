# v95 — exact dependency chain, missing-log diagnosis, and fix decision

No flash, reboot, mount-write, partition write, or filesystem repair. All
device access was read-only `adb exec-out dd` via `tools/m30_hfsx_read.py`.

## 1. Missing launchd.log tail — diagnosis

- `tools/m30_hfsx_read.py` reads the partition only with
  `adb exec-out dd if=/dev/block/by-name/USERDATA ...`; host writes go only to
  the output file. No device write path exists.
- The current `launchd.log` catalog record is `parent=306792`, `name=launchd.log`,
  `file_id=323453`. The literal `/var/log/launchd.log` path is not resolvable
  because the HFSX catalog has multiple `var` folders; the record was resolved
  directly by parent/name.
- The HFS+ extent-key parser was corrected host-side: key layout is
  `forkType(1), fileID(4), startBlock(4)` (commit with this report).
- Even with the corrected parser, the fork declares **158 blocks** but only
  **114 inline extents** are present, and the overflow extent B-tree has **no
  records for file_id 323453** (only metadata-file ids 1255–1263 exist).
- Therefore the last 44 blocks are **not recoverable read-only** from the
  catalog. No repair, journal replay, or raw carving was attempted. The valid
  extracted prefix is 466,944 B through `16:12:32`; hashes are in v94.

## 2. Exact dependency chain (from v91/v92 exact symbolication)

All entries below are **proven** stack frames from the pinned 20H392 symbols,
with UUID `51ccba45…df009a`; caller/callee relationships are the stack order.

### SpringBoard (pid 27)
1. `SpringBoard_t2` → `LSCopyServerStore`+784 →
   `___LAUNCH_SERVICES_IS_RESEEDING_ITS_DATABASE_AND_MAY_BLOCK__`+16 →
   `NSXPCConnection _sendInvocation…`+2024 →
   `__dispatch_mach_send_and_wait_for_reply`+532 → synchronous XPC wait.
   **Operation:** blocking fetch of lsd's server store while LS database is
   reseeding. Caller SpringBoard; callee lsd.
2. `SpringBoard_t0` → `LSContextInitCommon`+212 → `LSContextInitWithOptions` →
   `LaunchServices::Database::Context::_get` →
   `LSApplicationRecord initWithBundleIdentifier…` →
   `CCSModuleRepository` metadata update → `__os_unfair_lock_lock_slow`+200 /
   `__mach_continuous_time`+1256. **Operation:** unfair-lock wait inside LS
   context initialization, caller SpringBoard main/worker, callee internal LS
   lock.

### lsd (pid 98)
3. `lsd_t0` → `__LSServerCleanEphemeralMobileContainersForFirstBoot_block_invoke`+2508
   → `+[LSInstallProgressService beginListening]` block →
   `-[LSInstallProgressService performJournalRecovery]`+88 →
   `__dispatch_sync_f_slow`+140. **Operation:** synchronous dispatch of journal
   recovery on lsd's main queue. Caller first-boot cleanup; callee journal
   recovery.
4. `lsd_t1` → `MILaunchServicesDatabaseGatherer entryForBundle:inContainer:…` →
   `MIInstalledInfoGatherer bundleRecordWithError:` →
   `objc_msgSend$_populateBundleRecord:error:`. **Operation:** bundle scan /
   container registration; caller LS DB gatherer, callee MIInstalledInfoGatherer.
5. `lsd_t2` → `-[LSInstallProgressService restoreInactiveInstalls]`+120 →
   `__dispatch_group_wait_slow`+52 / `__dlock_wait`. **Operation:** group wait
   for inactive-install restoration.
6. `lsd_t3` → `LSDatabaseBlockingFetchClient getServerStoreBlockingWithCompletionHandler:`+48
   → `___LAUNCH_SERVICES_CLIENTS_ARE_WAITING_FOR_THE_DATABASE_TO_FINISH_SEEDING__`+32
   → `dispatch_group_wait_slow`. **Operation:** lsd client request waiting for
   seeding completion. Caller SpringBoard's XPC request (seen in #1); callee lsd
   seeding group.
7. `lsd_t4` in another sample → `MadGate copyActivationRecord:` / container
   recreation XPC wait — **inferred** as activation-record dependency; not
   present in all samples and not proven terminal.

**Proven cycle:** SpringBoard #1 waits on lsd #6; lsd #6 waits for seeding;
lsd #3/#4 are the seeding/container work; lsd #2 waits on restore group. No
single lock owner is proven. mobileactivationd did launch (v94) but was not
sampled in the surviving diagnostic, so it is **not** proven to be the terminal
holder.

## 3. Why 0432 failed and whether a safe retarget is possible

- Patch file `0432-m30-ls-firstboot-cleanup.patch` SHA
  `73e85efca2c2ed82f90c9281d7f4109495ab26c6e4b599f889f57c50626cb258` was
  applied in CI run 46360216735 (manifest line 149, build log confirmed).
- Runtime result: **zero `M30 LSCLEANUP` lines** in pstore SHA
  `16ac6d99…1d0f2d`. The correction never fired.
- Static dump from pinned cache gave function `LSServerCleanEphemeralMobileContainersForFirstBoot`
  at `0x181cebfd4`, subcache `.01`, file offset `0x1c8ffd4`, bytes
  `ff4305d1 fc6f10a9 f85f11a9`. A first version keyed on page offset `0x1c8ff000`
  did not fire; a signature scan for those 12 bytes anywhere in validated pages
  also did not fire.
- Therefore the live function bytes/page are **not the static cache bytes**.
  The live cache is a Cryptex/dyld4 path (0424/0426 diagnostics previously
  showed `/private/preboot/Cryptexes/OS/System/Library/Caches/` and the faulted
  vnode being a numbered subcache). The code may be from a different subcache or
  differ in bytes; no validated page contained the signature.
- A correctly targeted patch would need the **live** bytes and live vmaddr→file
  mapping from that Cryptex cache. Inventing a new byte pattern is not justified.

## 4. Root cause confidence

- **SpringBoard launched and stalled during LS initialization:** PROVEN
  (launchd v94 + exact stacks v91/v92 + framebuffer stop).
- **Cross-process LS seeding dependency cycle:** PROBABLE (stacks show all
  waits; terminal owner unproven).
- **Specific kernel-level cause:** UNKNOWN. No live code-page bytes for the
  first-boot cleanup function are preserved, and no kernel hook missed event is
  proven.
- **0432 fix does not apply to the live cache:** PROVEN by zero runtime lines.

## 5. Decision — No new kernel patch

No minimal functional fix is justified from the preserved evidence. Do not
patch SpringBoard/UIKit/LS or change code-signing. The only safe next step is a
read-only evidence experiment.

## 6. One minimal next experiment (no device write)

In CI, from the **same pinned rootfs release** (`5f2e2aa6…699b5`), extract the
Cryptex dyld cache files and dump the exact bytes/VM-address mapping for
`LSServerCleanEphemeralMobileContainersForFirstBoot`,
`-[LSInstallProgressService performJournalRecovery]`, and
`___LAUNCH_SERVICES_CLIENTS_ARE_WAITING_FOR_THE_DATABASE_TO_FINISH_SEEDING__`.
Compare with the static `.01` bytes already recorded. This identifies whether a
correctly targeted 0432 is even possible. Risk: none to partitions; only CI
storage and read-only host analysis. No physical test until a verified artifact
and BOOT-only scope are separately proposed.
