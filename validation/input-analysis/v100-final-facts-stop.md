# v100 — final facts: stop decision

**Decision: STOP. No patch, no candidate, no physical test.**

CI/host-only. No device access, flash, reboot, or write. `main` only.

## 1. Dispatch symbols — not resolved

CI `46435848729` (artifact `v100-final-facts`) tested seven tag/mask hypotheses for
the five GOT pointers in `.27.dylddata`. Only `ptr - 2^41` yields addresses that
fall inside any cache mapping:

| slot | raw pointer | mapped candidate | nearest symbol (NOT exact) |
|---|---|---|---|
| `0x1dac9bc08` | `0x2018dba52e0` | `0x18dba52e0` (`.03`, file `0x6e192e0`, r-x) | `-[OS_dispatch_data debugDescription].cold.1+2140` |
| `0x1dac9bc48` | `0x2018dba5358` | `0x18dba5358` (`.03`, `0x6e19358`, r-x) | same `+2260` |
| `0x1dac9bd40` | `0x2018dba5568` | `0x18dba5568` (`.03`, `0x6e19568`, r-x) | same `+2788` |
| `0x1dac9bf30` | `0x2018dba5a00` | `0x18dba5a00` (`.03`, `0x6e19a00`, r-x) | same `+3964` |
| `0x1dac9bfc0` | `0x201a6c81c04` | `0x1a6c81c04` (`.11`, `0x469dc04`, r-x) | `__ZN12RemoteBuffer6createEjymb+388` |

Exact-value lookup in the 8,705,811-symbol companion returns **zero** exact matches
for all five. Disassembly shows those mapped addresses are themselves another
layer of GOT stubs, e.g.:

```
18dba5568: adrp x16, 0x1e1d36000
18dba556c: ldr  x16, [x16, #2904]
18dba5570: br   x16
```

So the chain is at least two hops. No exact libdispatch symbol was obtained; the
nearest-lower names are cold-section symbols and are not evidence.

## 2. `_LSInstallProgressService` ivar at offset 72 — not resolved

CI `46435848729`: class-name string `_LSInstallProgressService` occurs at
`0x181d850b7` and `0x181e827ff` in `.01`. Both exact 8-byte pointer scans and
PAC-masked (low-48-bit) scans across all 43 caches found **zero** references, so
no `class_ro_t` could be identified and the ivar list was never reached. Modern
dyld4 ObjC metadata uses relative references; the current resolver only handles
absolute pointers. ivar name/type at `self+72` remains unknown.

## 3. What is proven vs unknown

Proven (unchanged from v91–v99):
- `performJournalRecovery` issues `dispatch_sync` at `0x181d10ea4` and blocks in
  `__dispatch_sync_f_slow +140`.
- `restoreInactiveInstalls` waits on `__LSDatabaseGetSeedingGroup()` with timeout
  `-1` at `0x181d0abf8` (`__dispatch_group_wait_slow +52`).
- SpringBoard waits synchronously for lsd's server store.
- The first-boot cleanup is the sole caller of `beginListening` /
  `StartAllServices` and must be preserved.

Unknown (required for any fix):
- exact libdispatch symbol at each of the five slots (two-hop chain unresolved);
- the ivar/type/name at `self+72`, hence the queue identity;
- whether that queue is held by the seeding worker or is the current queue
  (self-deadlock);
- whether the journal-recovery block's completion is required by its callers.

Because the dependency cycle's terminal owner and the semantics of the blocking
call cannot be established, no sync→async or any other byte change is justified.
Changing dispatch semantics without these facts would be speculative and is
explicitly forbidden.

## 4. Consequences

- Candidate BOOT `fa3cdd88…fe81e3` remains unsafe and inert — do not flash.
- No new patch was built; no CI kernel build was run in v100.
- Original BOOT backup, complete USERDATA image, SYSTEM and RECOVERY untouched.

## 5. Precise missing capability (not another broad diagnostic)

A single focused host/CI tool update is needed, not more data collection:
1. Follow GOT pointer chains to a fixed point (resolve each chained pointer,
   strip tag/PAC, repeat) until an address with an exact companion symbol is
   reached; record the import ordinal/symbol if the terminal is a bind.
2. Parse dyld4 ObjC relative pointers (`int32` relative to the field address) when
   locating `class_ro_t` and `ivar_t`, then read ivar 72.

Until those two mechanical gaps are closed, the shortest safe path is to stop.
No physical test is prepared.
