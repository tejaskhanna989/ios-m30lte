# v99 — libdispatch stub resolution and fix decision

Decision: **no fix is justified; do not flash any candidate.** No new kernel patch
or build. All work was CI/host-only; no device access, flash, reboot, or write.

## 1. The five stubs (exact artifacts)

CI `46428583818`, artifact `v99-ls-dispatch-stubs` (`stubs.json`, `stubs.log`).
Companion UUID `51ccba451fc23f19aed047050bdf009a`, 8,705,811 symbols.
All five are identical 12-byte GOT-indirect stubs in subcache `.01`:

```
b02c7bb0  adrp x16, 0x1dac9b000
f9..a210  ldr  x16, [x16, #slot]
d61f0200  br   x16
```

| stub VM | file offset | GOT slot | GOT subcache | on-disk pointer |
|---|---|---|---|---|
| `0x181d26d2c` | `0x1ccad2c` | `0x1dac9bc48` | `.27.dylddata` | `0x2018dba5358` |
| `0x181d26d14` | `0x1ccad14` | `0x1dac9bc08` | `.27.dylddata` | `0x2018dba52e0` |
| `0x181d26d80` | `0x1ccad80` | `0x1dac9bd40` | `.27.dylddata` | `0x2018dba5568` |
| `0x181d26e64` | `0x1ccae64` | `0x1dac9bf30` | `.27.dylddata` | `0x2018dba5a00` |
| `0x181d26e88` | `0x1ccae88` | `0x1dac9bfc0` | `.27.dylddata` | `0x201a6c81c04` |

**Exact symbol names are NOT recoverable from these bytes.** The on-disk pointers
are tagged values: none falls inside any of the 43 cache mappings (the GOT data
mapping is `0x1d5964000..0x1dcd14000`, `initProt=1/maxProt=3`). Subtracting
`1<<37` also yields unmapped addresses. Companion lookup by nearest-lower returns
only `__OBJC_CLASS_RO_$_TailspinSymbolicationClient + >2e12`, which is meaningless.
Decoding requires dyld4 chained-fixup metadata that this tool does not parse.

## 2. Operations established from call-site ABI + pinned v91 stacks

These are exact (not guesses) because the v91 symbolication names the *reached*
libdispatch functions and the call sites fix the argument registers:

| stub | call site | arguments | reached frame (v91) | operation |
|---|---|---|---|---|
| `0x181d26d80` | `restoreInactiveInstalls` `0x181d0abf8` | `x0` = `__LSDatabaseGetSeedingGroup()` (`0x181bf3950`), `x1 = -1` | `__dispatch_group_wait_slow +52` | `dispatch_group_wait(seeding_group, DISPATCH_TIME_FOREVER)` |
| `0x181d26e64` | `performJournalRecovery` `0x181d10ea4`; also `restoreInactiveInstalls` `0x181d0ac44` | `x0` = queue, `x1` = block | `__dispatch_sync_f_slow +140` | `dispatch_sync(queue, block)` |

`0x181d26d2c`, `0x181d26e88`, `0x181d26d14` are not on the proven blocked stacks;
their exact operations remain unknown.

## 3. Exact blocking edge

- **Main lsd thread:** firstboot cleanup block `+2508` → `dispatch_once` →
  `beginListening` block (`0x181d0a62c`) → `_objc_msgSend$performJournalRecovery`
  (`0x181d0a650`) → `dispatch_sync` at `0x181d10ea4` → `__dispatch_sync_f_slow`
  (blocked PC `0x181d10ea8`).
- **Worker lsd thread:** `restoreInactiveInstalls` (`0x181d0ab84`) →
  `dispatch_group_wait(seeding_group, FOREVER)` at `0x181d0abf8`.
- **SpringBoard:** `LSCopyServerStore` → synchronous NSXPC wait on lsd's server
  store, which requires seeding completion.

The journal-recovery block (`0x181d10ee4`) calls
`loadJournalledNotificationsFromDisk`,
`dispatchJournalledNotificationsToConnectedClients` and sets recovery flags — all
required side effects.

## 4. Why no fix is justified

A narrow correction would have to change `dispatch_sync` at `0x181d10ea4` into a
non-blocking form while preserving the recovery block. That requires proving three
things that are not proven:

1. **Queue identity:** `x0 = [self+72]` in `performJournalRecovery`. The ivar name
   and whether it is the access queue / main queue / a queue occupied by seeding
   are unknown. Without it, the cycle has no proven terminal owner.
2. **Stub identity:** the async counterpart is not established. `0x181d26e88` and
   the other two stubs cannot be named from the pinned image, so choosing one as a
   replacement would be a byte-level guess — explicitly forbidden.
3. **Ordering contract:** whether callers require the journalled-notification work
   to be complete on return is unknown. Changing sync→async could drop or reorder
   notifications and break install restoration.

The v98 candidate (`fa3cdd88…fe81e3`) remains **unsafe and inert** (entry bypass
removes `beginListening`/`StartAllServices`, and its page gate `0x1c8ff000` is
wrong). No physical test is prepared. Original BOOT backup and USERDATA untouched.

## 5. Shortest next experiment (CI/host only, ~1 pass)

One CI pass over the pinned rootfs, no patch:

1. Parse the ObjC class metadata for `_LSInstallProgressService` in subcache `.01`
   and report the ivar name at offset 72 (and offset 32).
2. Decode the dyld4 chained-fixup table for the five GOT slots in
   `dyld_shared_cache_arm64.27.dylddata` (`0x1dac9bc08/48/d40/f30/fc0`) to obtain
   the exact libdispatch target symbols.
3. Disassemble the async variant once identified and compare its ABI with the
   `performJournalRecovery` call site.

Only if (1) shows the sync target is the queue already held by the blocked seeding
work, and (2) yields an exact async target with a compatible ABI, is a one-call-site
patch justified. No physical action until then.
