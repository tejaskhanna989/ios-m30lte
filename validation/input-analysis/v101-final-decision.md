# v101 — final decision: stop code-patch path; restore accepted state

CI `46437497971` (one pass, artifact `v101-final-facts`). No device access, no
kernel build, no patch, no code-signature/security change.

## 1. GOT chains — terminal addresses resolved, exact symbols not

Each of the five GOT slots resolves through exactly two hops (tag `2^41`, then a
`.03` GOT stub), ending at a mapped r-x function with no exact companion symbol:

| slot | terminal VM | cache / file offset | prot |
|---|---|---|---|
| `0x1dac9bc08` | `0x18dba927c` | `.03` / `0x6e1d27c` | r-x (5/5) |
| `0x1dac9bc48` | `0x18dba9664` | `.03` / `0x6e1d664` | r-x (5/5) |
| `0x1dac9bd40` | `0x18dbaa794` | `.03` / `0x6e1e794` | r-x (5/5) |
| `0x1dac9bf30` | `0x18dbacddc` | `.03` / `0x6e20ddc` | r-x (5/5) |
| `0x1dac9bfc0` | `0x1a6c81c04` | `.11` / `0x469dc04` | r-x (5/5) |

`exact_lookup` over 8,705,811 companion symbols returns zero matches at every
terminal. Nearest-lower names are cold-section symbols and are not evidence.
**Fact 1 remains unresolved:** no exact dispatch symbol/import for any slot.

## 2. Ivar 72 — unresolved

`_LSInstallProgressService` string sites: `0x181d850b7`, `0x181e827ff` (`.01`).
The dyld4 relative-pointer scan (name field at `ro+16`, ivars at `ro+32`, both
layouts 20/32 bytes) over `.01` and all dylddata mappings produced **zero**
`class_ro_t` candidates. **Fact 2 remains unresolved:** ivar name/type at
`self+72` unknown.

## 3. Proven vs inferred

Proven: `dispatch_sync` at `0x181d10ea4` blocks in `__dispatch_sync_f_slow +140`;
`restoreInactiveInstalls` waits on `__LSDatabaseGetSeedingGroup()` with timeout
`-1` at `0x181d0abf8`; SpringBoard waits synchronously on lsd server store; the
first-boot cleanup is the sole caller of `beginListening`/`StartAllServices` and
contains the `__LSServerHasDoneFirstBootWork` guard (`cmn x8,#1; b.ne` at
`0x181cec4e4`).

Inferred, not proven: the cleanup re-runs because mutated USERDATA makes that
guard report first-boot work as not done; the queue at `[self+72]` is held by
seeding; callers require synchronous journal recovery.

Because both required facts remain unresolved and the terminal lock owner is
unknown, no sync→async or any other code change is justified.

## 4. Decision — option 2

**The current evidence does not justify a safe correction.** Confidence: high
for the stop decision (two independent blocking facts unresolved); moderate for
the state-difference hypothesis below.

Best supported route to a native lockscreen: reproduce the **only configuration
that ever visually confirmed it** — accepted v68 BOOT
`629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50` with the
complete original USERDATA release image
`5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5` — as a
single fresh restore followed by exactly one boot, with framebuffer and pstore
captured at the same point as the accepted run. All prior BOOT-only patch paths
(0432 variants) either never fired, were inert, or were proven unsafe; no kernel
cause is proven.

If that reproduction again stops at 4 presents, the only code-free hypothesis
consistent with all evidence is the first-boot marker read by
`__LSServerHasDoneFirstBootWork`: a USERDATA-state correction would let the
existing guard skip cleanup naturally while preserving every required side
effect. That requires explicit authorization for a narrow USERDATA write and is
out of scope here. No physical action was taken or is prepared in this task.

## 5. Project state

No patch, no candidate BOOT, no kernel build in v101. Original BOOT backup,
complete USERDATA image, SYSTEM and RECOVERY untouched. All evidence/hashes
preserved in prior reports.
