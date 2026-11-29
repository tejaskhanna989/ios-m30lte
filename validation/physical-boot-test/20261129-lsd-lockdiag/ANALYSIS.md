# lsd/SpringBoard stall analysis (v91)

Pstore SHA `701f80f21755f6cc3b4961ce70418652f5c113217e4ab63e821f817e76a84b25`,
141 records, four SpringBoard+lsd samples (samples 1–4), **no budget
truncation**. Slide `0x1da20000`; UUID `51ccba45…df009a` matched to the pinned
20H392 companion. Framebuffer still 3 presents / 30,326,400 B; no crash,
SBERR, NSException or FrontBoard record.

## SpringBoard (unchanged across all four samples)
- t0: `__os_unfair_lock_lock_slow`+200 / `__mach_continuous_time`+1256, stack
  in `LSContextInitCommon` → `LaunchServices::Database::Context::_get` →
  `LSApplicationRecord initWithBundleIdentifier` → CCSModuleRepository
  metadata update. A lock wait inside LaunchServices context initialization.
- t1/t4: `_pthread_mutex_unlock`+620 / `__pthread_cond_updateval`+280 — worker
  idle.
- t2: `__dispatch_mach_send_and_wait_for_reply` →
  `NSXPCConnection _sendInvocation` →
  **`___LAUNCH_SERVICES_IS_RESEEDING_ITS_DATABASE_AND_MAY_BLOCK__`** →
  `LSCopyServerStore` → `LSContextInitCommon`. A **synchronous XPC wait on
  lsd's server store**, explicitly on the LS-reseeding path.

## lsd (four samples, stable)
- t0: `__dispatch_sync_f_slow` →
  `-[LSInstallProgressService performJournalRecovery]` →
  `beginListening` → `LSServerCleanEphemeralMobileContainersForFirstBoot`.
  lsd's main queue is blocked in a synchronous dispatch.
- t2: `__dispatch_group_wait_slow` →
  `-[LSInstallProgressService restoreInactiveInstalls]` — waiting on a group.
- t3: `__dlock_wait` →
  **`___LAUNCH_SERVICES_CLIENTS_ARE_WAITING_FOR_THE_DATABASE_TO_FINISH_SEEDING__`**
  → `LSDatabaseBlockingFetchClient getServerStoreBlockingWithCompletionHandler:`
  — lsd itself is waiting for database seeding to finish while serving a
  client request.
- t1: `MILaunchServicesDatabaseGatherer` → container creation →
  `MIContainer _copyContainerForIdentifier` / `GetEligiblePersonaForBundle`,
  with a sample waiting on a synchronous XPC reply (`MadGate copyActivationRecord:`).
  This is the reseeding/container-registration work the waits depend on.

## Conclusion
This is a **LaunchServices database-reseeding dependency cycle/starvation**,
not a SpringBoard-only fault: SpringBoard blocks on a synchronous XPC fetch of
lsd's server store; lsd is blocked in its own journal-recovery / group wait /
database-seeding path and is performing first-boot container/activation work.
No single lock holder is proven — the evidence shows several mutually
dependent waits (SpringBoard→lsd XPC, lsd dispatch_sync/group wait, lsd
client-wait-on-seeding, activation XPC). The exact final holder is not sampled.

## Smallest justified functional fix (NOT applied)
No SpringBoard/UIKit/CCSModuleRepository patch is justified. The narrowest
candidate is to prevent the unnecessary first-boot LS database reseed /
container-clean path on this already-provisioned volume (the `LSServerClean
EphemeralMobileContainersForFirstBoot` / `performJournalRecovery` path), or to
make the activation-record lookup non-blocking, but neither is proven by these
samples alone. A targeted confirmation would sample mobileactivationd and the
activation XPC peer with the same bounded mechanism; no physical change is
justified before that.
