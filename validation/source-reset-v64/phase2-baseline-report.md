# Phase 2 — Reproducible v64 baseline report: the lock-screen presentation pipeline

Date: 2026-12-02. Branch `main`. Baseline: exact v64 source `49e8e046fe72fa827d2101ad0bf2635b1c393505` (reconstruction commit `73ee7383`, source diff vs v64 = 0 lines). No device operations and no source patches were introduced in Phase 2. This report synthesizes two read-only audits:

- `phase2-kernel-audit.md` — static audit of the 163 v64 kernel patches.
- `phase2-userspace-evidence.md` — audit of preserved v64/v62/v63/v68/v72+ physical evidence.

## 1. What the v64 baseline actually implements (kernel, source-verified)

The complete kernel-side path from a CoreAnimation commit to panel scanout:

1. **Surface publication.** `AppleCLCD : IOMobileFramebuffer : IOService` (`0046`) starts from `PE_current_console()` geometry, overridden on M30LTE to `phys=0xec000000, 1080x2340, rowBytes=4320` (`0403`). It publishes `fSurface`, a BGRA IOSurface over *the panel's physical memory itself* (`sweet_surface_create_physical`, `0046:717-739`). Selector 3 (`GetLayerDefaultSurface`) hands its Mach port to the calling client (backboardd) (`0046:387-390`). Selector 8 reports 1080x2340; selector 28 reports dot pitch 409.

2. **Submission.** Selector 4 (`SwapBegin`) only returns an incrementing id. Selector 5 (`SwapEnd`) copies a 0x46c-byte record into a kernel stack buffer and calls `swap(rec)`. At v64 **`swap()` only stages**: `memcpy(fPending, rec, 0x46c); fDirty = true` (`0056:62-75`). It does not touch pixels.

3. **Scanout.** Selector 6 (`SwapWait`) is a **no-op** (`0046:438-440` — shares the `default: break;` arm). There is no completion handshake at v64. The real copy is timer-driven: `vsyncFired()` at 60 Hz computes `flush = fDirty && (count % fFlushTicks) == 0`; at the M30 30 Hz setting `fFlushTicks = 2` (`0124`), so every second vsync it copies `fPending` to a heap record, clears `fDirty`, and calls `present(rec)`.

4. **The only panel write.** `present()` (`0046:227-305`, instrumented by `0124`) walks layers 0-3, requires `mask & (1<<layer)` and a nonzero surface id, resolves the id to a `SweetSurface`, skips the panel surface itself, clamps source/dest rects, and does a row-by-row `memcpy(w*4)` into `fPixels + dy*fRowBytes + dx*4`. No scaling, no format conversion. `vsyncFired()` also sends notification type 5 (six uint64 halves: count, timestamp, zeros) to registered clients via `IOUserClient::sendAsyncResult64WithOptions(..., kIOUserNotifyOptionCanDrop)`.

5. **Console contention.** fbcon writes text directly into the same physical scanout (`0003`, `0403`). The GUI is covered until the first `present()` triggers the `a5fb_noconsole=1` path (`0109:65`), which sets `sweet_console_muted=1`; panics still draw and pmsg mirroring continues (`0067`, `0406`).

6. **Nothing else.** There is no kernel-side `CA::Context::commit_transaction()` hook (`grep` finds only comments in `0046`/`0064`). The kernel does not launch SpringBoard/backboardd, does not decide scene/window creation, and has no real AMFI trust cache — only presence shims and post-validation in-memory byte fix-ups (0425 class-name, 0426 IRT, 0432-0436 full 16K hash blocks).

## 2. What the preserved evidence can and cannot establish

- v64: SpringBoard PID 26 and backboardd PID 57 alive in one surviving `M30 UI` sample; `SBERR=0`, `BBERR=13` benign; no surviving crash/`NSInternal`. **No `M30 FB:` telemetry exists at v64** (that instrumentation is patch 0442, post-v64), so no `v/sw/pr/copied/skip` counters, no staged/present records, and no selector trace survive. The only hard UI fact is the user's visual observation: **clean Apple logo**.
- Absence of `SMP SpringBoard`, `SBERR`, scene/window/CA records in v64 is labeled ring-wrap (16 KiB `pmsg` had wrapped, `clean=False`) or missing instrumentation — never proof those operations did not occur.
- v68 accepted lock screen had final surviving frame `v=97800 sw=11 pr=8 copied=70761600 skip=25`. The byte-exact v68 restore that produced only an Apple logo ended at `v=38400 sw=8 pr=7 copied=70761600 skip=21`. **Both copied exactly 70,761,600 bytes ≈ 7 full-frame copies** — so "frames were copied to the panel" is not the differentiator. The differentiator is what content was in the last copied frame and why submissions stopped increasing.
- Symbolicated v62/v63/v74 backtraces never named a lock-screen call; v63 disproved the serial/stderr theory; v119's CA diagnostic never executed (inert patch + missing root-device boot args).

## 3. Baseline invariants to preserve in Phase 3

1. Boot with the v64 cmdline: `debug=0xc serial=3 cpus=6 keepsyms=1 maxmem=292 rd=emmcroot0 emmcroot=USERDATA emmcprobe=1 emmcwrite=1 a5fb_noconsole=1 a5fb_keep_on=1` — keep `serial=3` (console→pmsg mirror) and `a5fb_noconsole` (the correct M30 arg).
2. Keep `SWEET`/A5XELTE/M30LTE macro set, IOKit service identities, CS/IRT policy and the full 16K validation path unchanged.
3. Keep all process-liveness and framebuffer telemetry observability that later patches provide when diagnosing — but add instrumentation only if it is referenced and executes (Phase 4 rule).
4. Never equate a surface creation, a SwapEnd, a swap id, a vsync notification, a live SpringBoard PID, or an Apple logo with a presented lock-screen frame.

## 4. Baseline gaps that Phase 3 must resolve (not conclusions)

| # | Gap | Why it matters | Evidence status |
|---|---|---|---|
| G1 | No v64 runtime record of staged/presented frames | Cannot tell whether the Apple logo was the last copied frame or an unrefreshed splash | v64 instrumentation absent (0442 is post-v64); ring wrapped |
| G2 | No kernel-observable CoreAnimation transaction boundary | Cannot identify which commit produced which swap, or whether a commit occurred at all | No CA hook in any v64 patch |
| G3 | SwapWait has no completion semantics at v64 | A compositor waiting on swap completion would never be released by the kernel | Source-verified no-op (`0046:438-440`) |
| G4 | `skip` grows while `sw/pr` freeze in failed boots | Submissions stop after a handful of full-frame copies even though vsync continues | Observed in v68-accepted vs failed restore comparison |
| G5 | No observation of lock-screen scene/window creation | Cannot locate the first userspace operation that fails | No instrumentation; ring wrap; backtraces inconclusive |
| G6 | Same copied-byte total across accepted and failed boots | Frame count alone is not a success criterion; content of the last present is decisive | Surviving v68 telemetry |
| G7 | IRT/CS fix-ups are in-memory byte edits after validation; no CS_VALID restore operation | Any entitlement failure caused by CS_VALID loss is policy-driven, not directly repairable via these patches | Source-verified (`0425`, `0426`, `0432`-`0436`) |

## 5. Reproducibility

- Baseline commit and verification: `git rev-parse HEAD`, `git diff 49e8e046 -- .github tools xnu` (empty), `find xnu/patches-minimal -name '*.patch' | wc -l` (163), `phase1-report.md`.
- Kernel claims: exact patch/line citations and commands in `phase2-kernel-audit.md` §Reproducibility.
- Evidence claims: file list and commands in `phase2-userspace-evidence.md` §6; all cited raw pstore SHA-256 values verified with `sha256sum -c`.

## 6. Phase 2 conclusion

The v64 baseline is fully reconstructed and documented. Kernel-side, the display path is a staged-swap + timer-present model with a no-op SwapWait and direct physical-framebuffer copies; code-signing/IRT fix-ups preserve stock validation policy and mutate only already-validated in-memory bytes. Userspace liveness is proven for v64 but **no v64 record proves any lock-screen frame was ever presented**. The first operation that fails cannot be named from v64 evidence alone; the highest-value gaps are G1/G2/G4/G5. No patch is proposed in Phase 2; Phase 3 will trace the presentation pipeline against these gaps, one hypothesis at a time.
