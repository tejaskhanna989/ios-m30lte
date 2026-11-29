# v68 diagnostic BOOT — pstore analysis (2026-11-29)

Raw pmsg: 16,372 B, SHA-256 `2a4ca923d40e5abef21e6b500c4b858c3d8dcbf71856a92e46b7241c2f622f19`,
168 records, `clean=False` (wrapped at head). Diagnostic confirmed active:
`M30 LS DIAG sample 0`, `M30 LS DIAG sample 1`, `M30 SMP budget reached,
output truncated`. The 2 KiB cap stopped output after two samples (by design).

## Confirmed
- `SMP SpringBoard[26] slide 0x640000 mh 0x100dc0000 budget 2 KiB` and
  `SMP backboardd[57] slide 0x640000 mh 0x100a04000 budget 2 KiB` — both
  processes were alive and sampled at ~45 s after start.
- SpringBoard t0: pc `0x1c2c51030`, lr `0x1c2c62b18`. Unslid by 0x640000:
  pc `0x1c261030`? (exact mapping below) — symbolication from the preserved
  iOS 16.7.16 symbol map resolves the exact pattern to
  `___commpage_gettimeofday_internal+0x350` with lr `_do_compat+0x18c`.
- backboardd t5/t7/t9 and SpringBoard t0 share the same
  `___commpage_gettimeofday_internal+0x350` / `_do_compat+0x18c` pattern;
  several other threads resolve to `_mach_msg_destroy_port+0x184`.
- Framebuffer reached only `v=7200 sw=4 pr=3 copied=30326400` (3 presents),
  all heartbeats `dirty=0`; no `SBERR`, `NSException`, `CRASH`, `FrontBoard`
  or `SBWindowScene` record.

## Interpretation
SpringBoard is **not** absent: it is alive and executing at the first sample.
The sampled PCs cluster in the shared libsystem time/IPC paths
(`commpage_gettimeofday`, `_do_compat`, `mach_msg_destroy_port`), but the
existing symbol map is incomplete for most backtrace entries, so the exact
blocking call is **UNVERIFIED**. The missing lockscreen frames remain
consequential to upstream content starvation, not a framebuffer fault.

## Next routine step (evidence-backed, no new patch)
The 2 KiB budget truncated after sample 1, so only one full sample exists.
Rebuild the BOOT payload with `m30samplebudget=8` (boot-arg only, same kernel
and patches), flash BOOT p12, boot once, pull pstore after ~6 min. This should
capture all 6 bounded samples and show whether the same PCs persist or the
process advances. No speculative SpringBoard/UIKit patch is involved.

## Second iteration — m30samplebudget=8 (BOOT SHA a4025545…e892)

pstore SHA `d584a9bd89e271a7b743835e26dfcf5d47841526014af02cbf4f991a3d3458fa`,
147 records, `clean=False`. `M30 LS DIAG sample 1` and `sample 2` survived
(sample 0 rotated out by the ring); budget marker at record 141. Both
SpringBoard[26] and backboardd[57] were sampled with slide `0x1c38000`.

- SpringBoard t0 is **byte-identical across sample 1 and sample 2**: pc
  `0x1c4249ad0`, lr `0x1d3739d08`, sp `0x16fbaa990`, and the same full
  backtrace. With the preserved partial symbol map this unslids to
  `_mach_msg_destroy_port+0x764` (large offset; symbolication incomplete), lr
  near a VUIPlaybackManager block symbol. A thread unchanged over 45 s is a
  stall, not a normal transient sample.
- backboardd t0 is unchanged too: pc `0x1c4249030` →
  `___commpage_gettimeofday_internal+0x350`, lr `_do_compat+0x18c`.
- Framebuffer still stops at `v=12600 sw=5 pr=3 copied=30326400`, all
  `dirty=0`; no SBERR/NSException/CRASH/FrontBoard record.

Conclusion: SpringBoard is alive but its main thread is stalled in a Mach/IPC
path; no scene content is produced. The exact function remains UNVERIFIED
because the available symbol map has large gaps. The 2-presents gap is
consequential, not causal.

Next smallest step: produce accurate symbolication from the pinned iOS 16.7.16
dyld `.symbols` in CI and map these unslid PCs (0x1c2611ad0, 0x1c2611030,
0x1d1b01d08, 0x1c2622b18) before any further functional patch.
