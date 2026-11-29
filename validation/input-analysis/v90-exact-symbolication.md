# v90 — exact SpringBoard thread symbolication

CI run `46286689293`, workflow `v90-symbolicate.yml`, GREEN. No device access,
flash, reboot or partition write for this investigation.

## Artifact provenance (verified)
- Source: pinned rootfs release `ios-root-20H392-44905109656`, image SHA-256
  `5f2e2aa6…699b5`; `SystemVersion.plist` verified 16.7.16 / 20H392.
- Companion `dyld_shared_cache_arm64.symbols`: SHA-256
  `e763b0eadab7aaa283e3075fc4ebcd9e824d35c834101e4dd99554265126b308`,
  592,101,376 B, 8,705,811 local symbols.
- Main cache `dyld_shared_cache_arm64`: SHA-256
  `76874e8375252ee643011ff8063f0cce12355f05cf5f9897a34e5679667a65aa`.
- UUIDs match: `51ccba451fc23f19aed047050bdf009a` (companion offset 88, main
  cache offset 400). Slide from pstore: `0x1c38000`.
- Every reported symbol is bounded: nearest-lower nlist value with the next
  higher nlist value proving the PC lies inside that symbol. No neighbouring
  build was used.

## SpringBoard t0 (unchanged across samples 1 and 2)
- pc `0x1c4249ad0` → unslid `0x1c2611ad0`:
  **`__mach_continuous_time` + 1256**, bounded by `___gettimeofday_with_mach`
  at `0x1c2612640`.
- lr `0x1d1b01d08` → unslid `0x1d1b01d08`:
  **`__os_unfair_lock_lock_slow` + 200**, bounded by
  `_os_unfair_lock_lock_with_options$VARIANT$armv81` at `0x1d1b02148`.
- Backtrace (unslid): LaunchServices
  `__ZL20_LSContextInitCommon...` +212 → `__LSContextInitWithOptions` +12 →
  `LaunchServices::Database::Context::_get` +108 →
  `-[LSApplicationRecord _initWithNode:bundleIdentifier:...]` +140 →
  `-[LSApplicationRecord initWithBundleIdentifier:allowPlaceholder:error:]` +52 →
  `CCSModuleRepository _queue_filterModuleMetadataByAssociatedBundleAvailability:` block +84 →
  `CCSModuleRepository _queue_updateAvailableModuleMetadataForAllModuleMetadata:` +52 →
  `CCSModuleRepository _queue_updateAllModuleMetadataForAllModuleMetadata:` +336 →
  `CCSModuleRepository _queue_updateAllModuleMetadata` +56 →
  `CCSModuleRepository _initWithDirectoryURLs:allowedModuleIdentifiers:` block +28 →
  `__dispatch_client_callout` +16.

**Conclusion:** SpringBoard's main thread is stalled inside
`__os_unfair_lock_lock_slow` (mach continuous-time wait path) while initializing
LaunchServices/ CCSModuleRepository module metadata. This is a lock wait, not
an exception, crash, or scene-creation call. The missing two presents are
consequential to this stall.

## backboardd t0
- pc `0x1c4249030` → `___commpage_gettimeofday_internal` + 848, bounded by
  `_kdebug_signpost_internal` at `0x1c261113c`.
- lr `0x1c2622b18` → `_do_compat` + 396, bounded by
  `_mach_msg_server_consume_unsent_message` at `0x1c2622e50`.
- Backtrace: `_do_compat`+1068 → `_mach_msg_destroy_port`+440 →
  `___CFRunLoopServiceMachPort`+156 → `___CFRunLoopRun`+1208. This is a normal
  CFRunLoop mach-port wait; not a blocker.

## Remaining uncertainties
- Device live DSC UUID was not captured in pstore; UUID match is to the pinned
  rootfs pair, not a device reading.
- Companion image list is empty in this cache layout, so framework attribution
  comes from exact symbol names, not path table.
- Pstore records truncate each backtrace at 253 bytes; deeper frames beyond 14
  are absent. Other SpringBoard threads were not fully symbolicated here.

## Smallest evidence-supported next experiment
No new functional patch. Symbolicate the remaining captured SpringBoard threads
(t1, t2, t4) with the same verified `.symbols`, and if one holds the
`os_unfair_lock`, capture a larger bounded sample (budget 12–16 KiB,
SpringBoard only) to identify the holder. This is CI/repository analysis only
until a new BOOT change is justified.
