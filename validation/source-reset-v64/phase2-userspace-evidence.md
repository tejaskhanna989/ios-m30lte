# Phase 2 — preserved userspace/presentation evidence for the exact v64 baseline

Date: 2026-12-02. Baseline: source commit `49e8e046fe72fa827d2101ad0bf2635b1c393505`
(v64), candidate packaged in `f1da00ac`, GREEN CI `45408136163`.

**Scope and honesty notice.** This is a read-only audit of *preserved evidence only*.
No source was changed; no device operation, flash, pull, reboot or patch was
performed. Every statement below is either a literal record quoted from a
preserved decoded pstore file or an explicitly labeled observation from a
preserved README/analysis/NOTES entry. Where a record is missing, the report
says whether that is **(a) ring-wrap / capture-window absence** (the 16 KiB
`pmsg-ramoops-0` ring had wrapped; `clean=False`), or **(b) no instrumentation
in that build**. Neither is proof that an operation never happened on device.
No lock-screen success is claimed for v64 or for any adjacent failed boot.

---

## 1. What v64 evidence proves about SpringBoard / backboardd being alive

Sources: `validation/physical-boot-test/20261124-ios-v64-boot/README.md`,
`stderr-extract.txt`, `decoded-pmsg.txt` (raw `pmsg-ramoops-0` SHA
`5331c2f90da194587d4f803fcef16cbdabef3b0241f55a25cb53a07751c8f1af`,
16372 bytes, 156 records, 131 `XNU:`-tagged, `clean=False`).

What is directly observable:

| Record / file | Literal content | What it proves |
|---|---|---|
| `decoded-pmsg.txt` `[084]` | `XNU: M30 UI: sb=26 bb=57 reason=none` | The compact UI-liveness diagnostic sampled SpringBoard **PID 26** and backboardd **PID 57** alive at one moment, with no captured NS exception reason. |
| `stderr-extract.txt` | `M30 UI: count=1`, `NSInternal: count=0`, `SpringBoard: count=0`, `SBERR: count=0`, `BBERR: count=13` | Exactly one surviving `M30 UI` sample; no `NSInternalInconsistencyException` string and no SpringBoard crash string in the surviving capture. |
| `stderr-extract.txt` / `decoded-pmsg.txt` `[000]`–`[022]` | 13 `BBERR` writes counted by the diagnostic; only three unique benign Objective-C duplicate-class warnings from `objc[57]` (`DualSenseHIDServicePlugin`: `GCGamepadHIDServicePlugin`, `GCHapticMotor`, `_GCHapticEvent`) backboardd-side | Backboardd PID 57 emitted benign `objc` duplicate-class warnings; no fatal error bytes survived. |
| `decoded-pmsg.txt` `[026]`–`[030]`, `[053]`–`[056]` | `CRASH containermanager[65] sig 10 ... reason ns 2 code 0xa: (none)`; `CRASH driverkitd[68] sig 9 ... reason ns 1 code 0x7: (none)` | The only surviving crash records are auxiliary daemons already seen before v64; **no** SpringBoard or backboardd crash record survived. |
| `decoded-pmsg.txt` `[123]`, `[126]` | `M30 IRT: patched (final state=3 ... csblk=3937 csfail=8 csvok=36903 cfa=3 cfi=5 cfp=0)` and a second sample `csblk=3944 csfail=8 csvok=36934 ...` | IRT reached final `state=3`; these are liveness/code-signing telemetry, not UI evidence. |
| v64 README | "Apple logo only", user-confirmed | The visible final frame was a clean Apple logo (same presentation as v62), not a lock screen. |

Limits that must be stated plainly:

- `sb=26 bb=57 reason=none` proves **process existence at a sample**, not that
  SpringBoard created a scene/window, not that CoreAnimation committed a
  transaction, and not that any UIKit content was rendered. v64's PID 26
  differs from v62's `sb=27` (`20261124-ios-v62-boot/README.md`), so even the
  sampled PID is not stable across boots.
- **No `SMP SpringBoard` telemetry survives in v64** (v64 README: "no `SMP
  SpringBoard` telemetry survived the wrap"). The sampler existed in v60/v62,
  so this is a **ring-wrap / capture-window absence**, not proof that no sample
  was ever taken. There is therefore no v64 PC/LR to symbolize.
- `SBERR: count=0` is the diagnostic's own survived count, not proof that
  SpringBoard never wrote to fd 2. The v64 README explicitly says the ring had
  wrapped and "a very early SpringBoard fd-2 write could have been overwritten…
  this is absence of evidence, not proof of absence."
- `NSInternal: count=0` / `SpringBoard: count=0` are string-absence results in
  a wrapped 16 KiB ring, not a clean bill of health.

Conclusion: v64 proves SpringBoard and backboardd were alive at a sampled
instant and that no fatal UI-process record survived the capture. It does
**not** prove any lock-screen code ran.

---

## 2. What the v64 framebuffer records prove — and do NOT prove — about panel presentation

Literal record census for `20261124-ios-v64-boot/decoded-pmsg.txt`
(`grep -ac` counts):

| Tag/pattern | Count in v64 | Note |
|---|---|---|
| `M30 FB:` | **0** | No `staged`, `present`, `done`, `wait`, `v=`, `sw=`, `pr=`, `copied=`, `skip=` or `ABI sel=` line exists in v64. |
| `SWEET SURF:` | 8 | Selector traces plus one surface-create record. |
| `SWEET FB:` | 23 | Backboardd / MobileGestaltHelper selector traces and `display on`. |
| `swap`, `A5XELTE FB:`, `Early boot complete`, `M30 CA` | 0 | No literal match in the v64 decoded file. |

Exact v64 surface record:

```
[144] @0x003cc2 len=136 XNU: SWEET SURF: backboardd create id 2 1080x2340 fmt 0x42475241 bpe 4 bpr 4352 planes 0 size 10186752 keys 11 -> 0x0
```

Other surviving `SWEET SURF` lines: `[141] sel 13`, `[145] sel 9`, `[146] sel
27`, `[147] sel 5`, `[148] trap 2`, `[149] trap 3`, `[154] sel 34`.
Surviving `SWEET FB` lines include `[044] backboardd sel 57`, `[047] sel 15`,
`[048] sel 22`, `[049] sel 29`, `[050] sel 33`, `[051] sel 79 in 2/0 out
0/1580 -> 0x0`, `[052] sel 74 in 1/0 out 1/64 -> 0x0`, `[133] SWEET FB:
display on`, `[135] backboardd sel 79 in 2/0 out 0/40 -> 0x0`, `[137] sel 27
out 0/3084`, `[138] sel 17 in 0/3084`, `[139] sel 84 in 0/4`, `[140] sel 50
in 2/0`, `[143] sel 68 in 1/8`, `[150] sel 4`, `[151] sel 68`, `[152] sel 5
in 0/1132`, `[153] sel 3`, and the **final surviving record**
`[155] SWEET FB: backboardd sel 55 in 1/72 out 0/0 -> 0x0`.

What these prove:

- The kernel FB service accepted backboardd's calls: a `1080x2340` BGRA
  (`fmt 0x42475241`), 4 bytes-per-pixel, 4352-bytes-per-row, 10,186,752-byte
  surface was created successfully (`-> 0x0`), and `display on` was issued.
  Backboardd was actively driving FB/SURFACE selectors in the captured window.
- Selector 79 was invoked twice with different output-size parameters (1580
  and 40 bytes), and selector 74 once with 64 bytes. These are **call-shape
  evidence only**: no response content, block IDs or scalar inputs were
  captured. (v68's later `M30 FB: ABI sel=79 ... out=0/40` is similarly only a
  call shape; the selector contract remains unobserved.)

What these do NOT prove:

- No `SWEET SURF` or `SWEET FB` record contains pixel content, a commit/present
  counter, or a source identifier. None proves a buffer was copied to the
  panel, that `AppleCLCD::present()` ran, or that the displayed pixels changed
  from the Apple logo.
- There is **no `M30 FB:` record of any kind in v64**, so there is no v64
  `sw`/`pr`/`copied`/`v`/`skip` state to compare. This is **(b) no
  instrumentation in that build**: per `NOTES.md` 2026-11-24 "UI presentation
  source check and v65 diagnostic plan", patch `0442` (the direct-pstore `M30
  FB: staged/present/done/v=...` telemetry) was introduced **after v64, in
  v65**. It is not correct to attribute v64's missing `M30 FB:` lines to ring
  wrap.
- Early `SWEET FB: swap ...` / `A5XELTE FB: frames=...`-style records seen in
  the earlier v60 capture are absent here. `NOTES.md` attributes that to the
  **16 KiB ring wrap plus `a5fb_noconsole=1`** bypassing the console→pmsg
  mirror in v61/v62/v64. That is **(a) capture-window absence**: it does not
  prove no swap or present ever happened.
- The user-confirmed final frame was a clean Apple logo. A stable Apple logo is
  consistent with either "no new frame was presented" or "the same logo frame
  was re-presented"; pstore alone cannot distinguish those.

---

## 3. Exact final-frame comparison: v64 vs accepted v68 (and the failed v68 restore)

### 3.1 v64 — no comparable final frame state exists

The last surviving v64 record is a selector trace, not a frame-state record:

```
[155] @0x003faa len= 74 XNU: SWEET FB: backboardd sel 55 in 1/72 out 0/0 -> 0x0
```

There is no v64 line containing `v=`, `sw=`, `pr=`, `copied=` or `skip=`.
Therefore **swap count, present count, copied bytes, `v` counter and `skip`
are unobserved for v64** — not zero, not stalled, simply not recorded by any
v64 diagnostic.

### 3.2 v68 accepted boot — final frame state

Source: `20261125-ios-v68-boot/decoded-pmsg.txt` (raw SHA
`7918d7b8c59dbc51cc2f962e2a065e44122961b5056b6fc8a8098c65c0b26128`,
16372 bytes, 151 records, `clean=False` from one leading wrapped-ring
bad_magic). The accepted status comes from `observation.txt`, not from these
records: user-confirmed persistent iOS lock screen at ~10 min and still at
~25 min after boot.

Surviving present/completion records (literal names):

```
[000] XNU: M30 FB: done #4 copied=10108800
[001] XNU: M30 FB: notify mask=0x0 done=4
[016] XNU: M30 FB: done #5 copied=10108800
[017] XNU: M30 FB: notify mask=0x0 done=5
[018] XNU: M30 FB: done #6 copied=10108800
[019] XNU: M30 FB: notify mask=0x0 done=6
[025] XNU: M30 FB: done #7 copied=10108800
[026] XNU: M30 FB: notify mask=0x0 done=7
[027] XNU: M30 FB: done #8 copied=10108800
[028] XNU: M30 FB: notify mask=0x0 done=8
```

(The preserved `analysis.txt` calls these "presents #5–#8"; the literal
decoded records are `done #5`–`done #8` plus `notify mask=0x0 done=5..8`.
The earlier `staged`/`present` records were overwritten by the ring.)

Final surviving frame-state record, repeated unchanged through the last
record of the capture:

```
[150] @0x003f86 len=110 XNU: M30 FB: v=97800 sw=11 pr=8 copied=70761600 skip=25 last=1 dirty=0 power=0 cl=1 ticks=2
```

### 3.3 v68 byte-exact BOOT+USERDATA restore — negative adjacent result

Source: `20261202-v68-userdata-restore/decoded-pmsg.txt` (postboot raw SHA
`c92746b250a75f2536eaa844a4cb71bdbbd02b45b279bf82daaa16fc72808630`,
16461 bytes, decoder consumed 16372 bytes, 173 records, `clean=False`).
USERDATA `5f2e2aa6...` and BOOT `629843b5...` were byte-exact restorations,
yet the user reported **Apple logo only** at ~10 and ~17 min (and again after
a second boot at ~12 min). Literal surviving records: 4 `staged` (#1–#4), 4
`present` (#1–#4), 7 `done` (#1–#7), final:

```
[172] @0x003f87 len=109 XNU: M30 FB: v=38400 sw=8 pr=7 copied=70761600 skip=21 last=1 dirty=0 power=0 cl=1 ticks=2
```

The written `analysis.txt` phrase "8 staged swaps / 7 presents" corresponds
to the **final counters** `sw=8 pr=7`; the literal decoded file contains only
4 `staged` and 4 `present` lines (the rest were overwritten). This report
quotes the records, not the paraphrase.

### 3.4 Exact numeric deltas

| Field | v64 | v68 accepted (lock screen) | v68 restore (Apple logo) |
|---|---|---|---|
| swap counter `sw` | **not recorded** (no `M30 FB:` instrumentation in v64) | `11` | `8` |
| present counter `pr` | **not recorded** | `8` | `7` |
| `copied` bytes | **not recorded** | `70761600` | `70761600` |
| `v` counter | **not recorded** (last record is a `SWEET FB` selector trace) | `97800` | `38400` |
| `skip` | **not recorded** | `25` | `21` |
| completion records | none; final record `SWEET FB sel 55` | `done #4..#8`, `notify mask=0x0 done=4..8` | `done #1..#7` |
| final visual (user) | Apple logo only | persistent lock screen | Apple logo only |

Between the two boots that *did* record frame state, `copied` is identical
(`70761600`), but the accepted boot advanced further (`pr` 8 vs 7, `sw` 11 vs
8, `skip` 25 vs 21, `v` 97800 vs 38400). The failed restore froze at
`v=38400` with `sw/pr` fixed while `v` and `skip` kept changing. This is
correlational telemetry: neither counter set identifies the pixels presented,
and the difference is **not** attributable to BOOT or USERDATA bytes (both
were byte-exact) per `20261202-v68-userdata-restore/analysis.txt`. No causal
claim is made here.

---

## 4. What the symbolicated backtraces (v62/v63, with v60/v74 context) showed — and why they are inconclusive

Sources: `20261124-ios-v62-boot/symbolication/README.md`,
`20261124-ios-v62-boot/decoded-bootlog.txt`,
`20261124-ios-v63-boot/deep-symbols.md`, `deep-symbols.json`,
`20261124-ios-v60-boot-long/decoded-bootlog.txt` + `analysis.txt`,
`20261126-v74-lockdiag-boot/analysis.txt`, and `NOTES.md` 2026-11-24 … 2026-12-02.

What was observed:

- v62 `SMP SpringBoard[27] slide 0x3f420000 mh 0x100008000`; main thread
  `pc 0x201a31030` → unslid `0x1c2611030`, `lr 0x201a42b18` → unslid
  `0x1c2622b18`, repeated in the v60 long run (different slide
  `0x326c000`). v60 recorded three identical SpringBoard PC/LR samples with
  `CRASH: 0`, `NSInternal: 0`, `reason=: 0`, `state=4: 0`.
- Nearest-symbol attribution from the genuine 20H392 dyld local-symbol table:
  PC → `___commpage_gettimeofday_internal +0x350`; LR → `_do_compat +0x18c`
  / `fprintf_stderr +0x2e8`; frame `0x201a42db8` → `_do_compat +0x42c`;
  frame `0x201a31524` → `_mach_msg_destroy_port +0x1b8`. This was read as
  "stuck in the libsystem stderr/`write(2)` path", motivating v63's removal of
  `serial=3`.
- Deeper v62 frames resolved to `VUIPlaybackManager activePlayer`,
  `VUIMediaLibraryApplicationController …`, `VUIMediaInfoFetchController
  _prewarmIndices`, `IKDOMDocument createComment`, plus `NotesSupport`
  swift stubs and a PaperKit ivar. `deep-symbols.md` states three other frames
  resolve only to **data/stub symbols** (section 16 `n_type=30`, section 31),
  so their attribution is unreliable.
- v63 (remove only `serial=3`) was **REJECTED**: blank screen, pstore 3550
  bytes, 45 records, **zero `XNU:` records** (40 `adbd`, 4
  `ArmToArm64Assembler`, 1 `cutils-trace`). The stderr/serial hypothesis was
  rejected by the experiment itself.
- v63 README explains the mechanism: the console→pmsg mirror is hooked only in
  `fbcon_transmit_data()` in `pexpert/arm/pe_serial.c`, and removing
  `serial=3` removed both framebuffer text and all `XNU:` pstore capture.
- v74 (2026-11-26) later produced byte-identical SpringBoard/backboardd t0
  PC/LR across samples (`pc 0x20c4c1030`, `lr 0x20c4d2b18`); symbol lookup
  resolved the first frames only to `objc_msgSend` stubs, deeper frames to
  data/stub symbols. `analysis.txt` says: "Concrete failing SpringBoard call
  is therefore STILL UNNAMED." Its 253-byte sampler lines consumed the ring:
  only 4 FB records (`copied=0`, `sw=0`) and **no SWEET SURF records**
  survived; "this capture cannot assess framebuffer presentation."

Why inconclusive:

1. These are **nearest-preceding symbols with positive offsets** (`+0x350`,
   `+0x2e8`, `+0x42c`, `+0x1b8`, etc.), not exact function attribution; the
   sampled PC can be anywhere after the named symbol.
2. Backtrace chains were reconstructed with frame pointers that resolve into
   data/stub sections; symbolication itself flags them unreliable.
3. The sampled frames are media playback / IKit / NotesSupport, not
   SpringBoard lock-screen or CoverSheet code. Either the sample is stale or
   misattributed, or SpringBoard was in an unrelated media path. Neither
   supports the stderr theory.
4. v63's intervention falsified the predicted fix (blank screen, no XNU log),
   so the symbolication cannot be used as a root-cause claim.
5. v64 has **no surviving `SMP SpringBoard` sample at all** (ring wrap), so
   none of these symbolicated addresses belongs to the v64 baseline capture.
6. The later `CA::Context::commit_transaction()` diagnostic
   (`physical-boot-test/first-transaction-callstack.md`, `NOTES.md`
   2026-12-02 v119) never produced data: patch `0460` was inert dead code
   (`strings` of the flashed kernel had no `M30 CA: sample`), the boot lacked
   root-device boot args, panicked at `IOKitBSDInit.cpp:975`, and contained
   **zero `M30 CA` records**. It is a failed/never-executed diagnostic, not
   evidence of a CoreAnimation commit in v64.

---

## 5. Explicit list of "never observed" in v64 (required for a lock screen)

For each item the reason for non-observation is labeled:
**(R)** = ring/capture-window absence possible (early records could have been
overwritten; `clean=False`), **(I)** = no such instrumentation existed in the
v64 build, **(V)** = direct user visual observation contradicted it.

1. **No `SBWindowScene` creation record** — **(I/R)**. No scene/window-creation
   diagnostic existed in v64; no `SBWindowScene`-like symbol or string appears
   in `decoded-pmsg.txt`. Absence is not proof SpringBoard never created a scene.
2. **No CoreAnimation commit record (`CA::Context::commit_transaction()` /
   `M30 CA:`)** — **(I)**. `M30 CA:` diagnostics first appear in the failed
   v119 plan (Section 4); v64 has zero such records. No commit is observed.
3. **No lock-screen-specific symbol or string** — **(R/I)**. No `CoverSheet`,
   lock-screen view, wallpaper/clock/unlock control or similar symbol appears
   in the v64 decoded capture. No lock-screen-specific instrumentation existed
   in v64, and early records could have wrapped.
4. **No framebuffer present/commit record of any kind** — **(I)**. Zero
   `M30 FB:` lines: no `staged`, `present`, `wait`, `done`, `v=`, `sw=`, `pr=`,
   `copied=` or `skip=` values. The `0442` telemetry that records these began
   in v65, not v64.
5. **No framebuffer present with lock-screen content** — **(V/I)**. The final
   user-observed frame was a clean Apple logo. No record contains pixel
   content, so no lock-screen pixels were ever observed being presented.
6. **No `M30 FB: ABI sel=` records** — **(I)**. That selector trace was added
   in v68's `0445`; even the accepted v68 boot lost them to ring wrap. v64
   selector-79 inputs/outputs were never captured.
7. **No `SMP SpringBoard` sample record in v64** — **(R)**. The sampler existed
   in v60/v62 and produced records there; v64's capture contains none. This is
   a wrapped-ring absence, not evidence that SpringBoard was never sampled.
8. **No SpringBoard/backboardd crash, `NSInternal`, or `SBERR` record** —
   **(R)**. `stderr-extract.txt` reports `count=0` for each in the surviving
   capture; the v64 README explicitly warns an early fd-2 write could have
   been overwritten. This is *absence of failure evidence*, not evidence of
   successful UI presentation.
9. **No `Early boot complete` / `A5XELTE FB: frames=` record** — **(R)**.
   No literal match in the v64 decoded file; early console→pmsg mirroring was
   bypassed later by `a5fb_noconsole=1` and the ring had wrapped.

Nothing in this list proves these operations did not occur on device. It
defines only what the preserved capture cannot show.

---

## 6. Reproducibility — exact files and commands used

All paths below are relative to `/home/tejas/Projects/m30lte-ios` unless noted.

Files read (preserved evidence):

- `validation/physical-boot-test/20261124-ios-v64-boot/README.md`,
  `stderr-extract.txt`, `decoded-pmsg.txt`, `decoded-pmsg.json`, `SHA256SUMS`.
- `validation/physical-boot-test/20261125-ios-v68-boot/README.md`,
  `observation.txt`, `analysis.txt`, `decoded-pmsg.txt`, `SHA256SUMS`.
- `validation/physical-boot-test/20261202-v68-userdata-restore/README`-level
  `analysis.txt`, `second-boot.log`, `decoded-pmsg.txt`, `raw/pmsg-postboot.bin`.
- `validation/physical-boot-test/20261124-ios-v62-boot/README.md`,
  `decoded-bootlog.txt`, `symbolication/README.md`,
  `symbolication/springboard-pc-lr.json`.
- `validation/physical-boot-test/20261124-ios-v63-boot/README.md`,
  `deep-symbols.md`, `deep-symbols.json`, `decoded-pmsg.txt`.
- `validation/physical-boot-test/20261124-ios-v60-boot-long/README.md`,
  `analysis.txt`, `decoded-bootlog.txt`.
- `validation/physical-boot-test/20261126-v74-lockdiag-boot/analysis.txt`,
  `decoded-pmsg.txt`.
- `validation/physical-boot-test/first-transaction-callstack.md`.
- `NOTES.md` sections 2026-11-24 through 2026-12-02 (notably: "deeper
  backtrace symbolication and v64 diagnostic plan", "v64 physical result",
  "UI presentation source check and v65 diagnostic plan", "v65 physically
  rejected", "v68 BOOT-only physical test", "v119 physical boot FAILED",
  "authorized v68 USERDATA restoration", "Phase 1 reconstruction COMPLETE").
- `validation/source-reset-v64/phase1-report.md` (baseline provenance).

Integrity verification actually run (all lines `OK`):

```sh
cd validation/physical-boot-test/20261124-ios-v64-boot && sha256sum -c SHA256SUMS
cd validation/physical-boot-test/20261125-ios-v68-boot && sha256sum -c SHA256SUMS
```

Record census and extraction actually run (`grep -a` because the decoded text
contains stray non-UTF-8 bytes from wrapped ramoops framing; `|| true` used
where a zero match returns exit 1):

```sh
cd validation/physical-boot-test/20261124-ios-v64-boot
head -3 decoded-pmsg.txt
cat stderr-extract.txt
grep -ac "M30 FB:" decoded-pmsg.txt || true          # 0
grep -ac "SWEET SURF" decoded-pmsg.txt || true       # 8
grep -ac "SWEET FB" decoded-pmsg.txt || true         # 23
grep -ac "BBERR" decoded-pmsg.txt || true            # 7 visible lines (13 counted by diagnostic)
grep -ac "SBERR" decoded-pmsg.txt || true            # 0
grep -ac "XNU:" decoded-pmsg.txt || true             # 131
grep -aE "SWEET|M30|FB:|SURF|swap|present|v=|copied|skip|IRT|CRASH|NSInternal|SpringBoard" decoded-pmsg.txt
grep -a "^\[1" decoded-pmsg.txt | tail -8            # final records [148]..[155]
tail -45 decoded-pmsg.txt | cat -v                   # framing ISSUE/bad_magic lines

cd ../20261125-ios-v68-boot
grep -aE "M30 FB|SWEET SURF|present|copied|skip|SWEET FB|IRT: patched|SBERR|CRASH" decoded-pmsg.txt | cat -v
grep -ac "M30 FB: staged" decoded-pmsg.txt || true   # 0 (overwritten)
grep -ac "M30 FB: present" decoded-pmsg.txt || true  # 0 (overwritten)
grep -ac "M30 FB: done" decoded-pmsg.txt || true     # 5
grep -a "done #8\|done=8\|done #5\|done #6\|done #7" decoded-pmsg.txt
tail -6 decoded-pmsg.txt | cat -v                    # final [150] v=97800

cd ../20261202-v68-userdata-restore
grep -aE "M30 FB|SWEET SURF|swap|present|copied|skip|SWEET FB|IRT: patched|SBERR|CRASH|v=" decoded-pmsg.txt | cat -v
grep -ac "M30 FB: staged" decoded-pmsg.txt || true   # 4
grep -ac "M30 FB: present" decoded-pmsg.txt || true  # 4
grep -ac "M30 FB: done" decoded-pmsg.txt || true     # 7

cd ../20261124-ios-v62-boot
grep -a "SMP SpringBoard" decoded-bootlog.txt
cd ../20261124-ios-v60-boot-long
grep -a "SMP SpringBoard" decoded-bootlog.txt
```

The decoded text files were produced previously with the preserved decoder
`tools/decode_pmsg.py`; its documented invocation (not re-run during this
read-only audit) is:

```sh
python3 tools/decode_pmsg.py raw/pmsg-ramoops-0 -o decoded-pmsg.txt --json decoded-pmsg.json
```

Their SHA-256 values are certified in each directory's `SHA256SUMS` and were
verified above. No device, pstore-pull, flash, reboot, patch or source command
was run for this audit.

---

## Bottom line

- v64: SpringBoard PID 26 and backboardd PID 57 were alive at one sampled
  instant; no fatal UI-process record survived; the visible result was a
  clean Apple logo. There are **no v64 frame-state counters at all**, because
  the `M30 FB:` instrumentation did not exist until v65.
- v68 accepted: persistent lock screen was **visually observed**; its final
  surviving frame record is `v=97800 sw=11 pr=8 copied=70761600 skip=25`.
- A byte-exact v68 BOOT+USERDATA restore still produced an Apple logo with
  `v=38400 sw=8 pr=7 copied=70761600 skip=21` — same copied-byte total, lower
  counters — so bytes alone do not explain the accepted result.
- Symbolicated v62/v63/v74 PC/LR samples never named a failing lock-screen
  call; v63 falsified the stderr hypothesis and v119's CA diagnostic never
  captured data.
- Absence of lock-screen records in v64 is reported as absence/Instrumentation
  gap, never as proof that lock-screen code did not run. **No lock-screen
  success claim is made for v64 or any adjacent failed boot, and no patch is
  proposed.**
