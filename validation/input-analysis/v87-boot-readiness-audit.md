# v87 — Comprehensive boot-readiness audit (2026-11-29)

READ-ONLY. No flash, reboot, erase, format, partition write, or device access
was performed for this audit. CI-first; no local rootfs rebuild.

## Scope and method

Subsystem audits ran in parallel over actual source patches, CI
manifests/verification reports, saved launchd logs, decoded pstore captures,
and the accepted-v68 evidence. Findings are classified CONFIRMED BLOCKER,
LIKELY BLOCKER, NON-BLOCKING ISSUE, or UNVERIFIED. Absence of a record in a
wrapped 16 KiB ring is never treated as proof of absence.

## Cross-boot pstore matrix

| capture | SHA-256 (pstore) | XNU rec | SpringBoard | SBERR | lsd | backboardd | presents | FBT | CRASH |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| v68 accepted (lockscreen) | `7918d7b8…6128` | 151 | present | 3 | 0 | 0 | 8* | 0 | 0 |
| v81 = v68 BOOT + v79 USERDATA | `952a0484…15eb5` | 161 | 0 | 0 | 0 | — | 3 | 0 | 0 |
| v87 pull #2 | `4a30b527…676a` | 171 | 0 | 0 | 0 | 38 | 3 | 7 | 4 |
| v87 BOOT + pruned | `43682768…591c8` | 182 | 0 | 0 | 6 | 37 | 5 | 40 | 4 |
| v68 BOOT + pruned (full ring) | `8302e5e3…de4154` | 160 | 0 | 0 | 0 | 37 | 6 | 0 | 0 |

\* v68's decoded heartbeat format reports `v=97800 sw=11 pr=8 copied=70761600`;
the 8-frame/70.7 MB count is documented in `NOTES.md` and v82 §3.5.

## Display / input / lockscreen findings (completed audit)

- **CONFIRMED BLOCKER (proximate):** no SpringBoard-authored UI content is ever
  composed in a failing boot. Frame counts: 3 (v81, v87), 5 (pruned), 6
  (v68 BOOT + pruned), versus 8 in the accepted lockscreen boot. All heartbeats
  after the last present carry `dirty=0` — the panel is idle, holding the last
  copied frame via `a5fb_keep_on=1`.
- **LIKELY BLOCKER:** SpringBoard → FrontBoard service publication / scene
  creation (v82 Stage 4/5). `bootstrap_check_in` of
  `com.apple.frontboard.systemappservices` has never been observed. This is a
  visibility gap, not a proven failure.
- **NON-BLOCKING:** framebuffer driver is idle, not wedged; the apparent
  SwapWait is closed by the following present; FBT budget truncation is a
  logger cap; default-on sampler (patch 0054) evicted evidence but did not
  cause the failure; `securityd sel 10 → 0xe00002c7`, duplicate-class warnings,
  `driverkitd` SIGKILL, IRT `state=2` labels and `cs_invalid_page … allowing`
  are non-causal side effects.
- **NON-BLOCKING:** touch is not required for lockscreen display — the accepted
  v68 lockscreen boot had `m30touch`/`m30touchhid` absent and no injected input.
  Patch 0451 is gated off; the reported 0077/0078 "UI touch" labels do not map
  to files in this tree.
- **UNVERIFIED:** exact failing call; whether SpringBoard ever started in the
  latest boots (all rings wrapped at head); which USERDATA volume any boot
  actually ran (no boot-time volume identity record).

## Rootfs / early userspace / security findings (completed audit)

- **CONFIRMED BLOCKER:** the complete v68 userspace has **never been physically
  booted** since the CI rebuild. The only volume tested in recent boots is the
  pruned image `96a87cf0…dee4c` (68 plists + 4 daemons removed). The byte-exact
  complete image (`5f2e2aa6…699b5`, CI `46239350030`, 491 launchd plists,
  20,445 total plists, 44 dyld-cache files / 3,330,359,296 B, `fsck` OK) was
  published but the 20 GiB Heimdall transfer failed at 0%. All conclusions
  about "complete vs pruned" from physical boots are therefore **untested** on
  the complete rebuild.
- **LIKELY / UNVERIFIED — pruned-volume state, not a specific daemon:** the
  prune CI workflow copies the release image and removes 68 plists + 4
  executables, but does **not** perform the `SetupDone`/activation baking that
  the ramdisk-stage manifest specified. Whether setup/activation state differs
  from the accepted volume is unproven (rings wrapped; no direct read). The
  service-graph audit shows that several removed names are **not** blockers:
  `IOMFB_FDR_Loader` exits(1) in the good boot before SpringBoard check-in;
  `mediaserverd`, `CommCenter`, `locationd` and `assertiond` have no proven UI
  gate; `containermanagerd` and `MobileGestaltHelper` were observed running in
  the pruned boot despite being excluded in the manifest. No single removed
  daemon explains the failure.
- **NON-BLOCKING (fail-closed / historical):** `launchd_cache_loader` AMFI
  IOKit dependency (`0415`), early `mac_policy_register` (`0412`),
  `/sbin/fsck` platform-binary panic (`0419`), `_amfi == NULL` (`0411`),
  16K code-directory readback (`0418`, `0432`–`0436`) are fixed and fail
  closed. `0417` (16K pages) was physically reverted after early-boot failure
  and must not be re-enabled without new evidence. `0425`/`0426` fix-ups are
  in-memory post-`cs_validate_page()` rewrites, not trust bypasses.
  `securityd sel 10 → 0xe00002c7`, `cs_invalid_page … allowing`, duplicate
  class warnings and `driverkitd` SIGKILL are side effects, not causes; v69 —
  the first failing boot — had zero `sel 10` records.
- **UNVERIFIED:** exact filenames of the 68 removed plists are in an
  unpublished CI `prune-report.json`; which USERDATA volume any boot mounted
  (no boot-time volume identity record); whether Stage 4 truly failed or was
  simply never instrumented; whether restoring the complete image would
  restore the lockscreen; whether the failed transfer partially wrote data.

## Kernel / platform / IOKit findings (completed audit)

- **CONFIRMED BLOCKER (reproducibility, not a runtime fault):** the accepted
  v68 BOOT is internally consistent and hash-verified on disk and on the
  device (kernel `b5e3b704…16c163f83`, payload `5a4fc4b7…b060`, shim
  `2d7aea80…`, ADT `2dc36c05…`), but it is **not reproducible from the current
  tree as configured**. `ui_exact=true` deletes patches `0453`–`0457` from the
  CI staging copy while the strict provenance gate (`verify_patch_provenance.py`,
  `xnu.yml:173,204-215`) requires every patch in `xnu/patches-minimal/` to be
  applied or allow-listed; `SKIP-ALLOWLIST.txt` does not list those five, so an
  exact-UI build cannot currently pass GREEN. v68 commit `18322e15` has 167
  patches; current tree has 178 (11 additions). No manifest pins the v68
  kernel hash. This is a provenance risk for any new build, not an explanation
  for the current failing boots (the device still has the accepted image).
- **LIKELY BLOCKER (outside kernel):** current USERDATA content/state — same
  accepted BOOT with pruned USERDATA gives 6 presents / 60,652,800 B and no
  lockscreen; the complete original image rebuild has never been booted.
- **NON-BLOCKING but drift:** `SweetCPU IONameMatch='arm,cortex-a53'` does not
  match shipped ADT CPU nodes (`samsung,exynos7885|ARM,v8`), so `cpus=6` is
  likely ineffective and `SweetCPU::startAll()` never runs; bypasses are
  already in-tree and the accepted boot proves it is not a UI blocker.
  `9999d` allow-list justification is half-true (host `mkadt.py` would
  regenerate a different ADT); `9998b` comment cites stale ADT hash
  `75ec0700…` while the actual embedded array is `2dc36c05…`; AMFI stand-in
  `0415` returns success for every selector, not just launchd cache selector 6.
  These are documentation/faithfulness issues, not current boot blockers.
- **NON-BLOCKING:** historical panics (v12 CS, v15 16K alignment, v16 AMFI,
  v20/v21 fsck platform binary, v34 recursive lock) are superseded; no kernel
  panic survives in current captures. `CRASH driverkitd sig 9` and securityd
  `sel 10` denials appear in accepted and failing boots alike.
- **Kernel-side stop point:** ADT restore, platform match, GICv2/timer, BSD
  init, launchd, dyld cache, AMFI stand-in, IOMFB surface, IRT `state=3` and
  six presents all complete; last record is `v=33000 sw=8 pr=6
  copied=60652800 … dirty=0` with vsync continuing and no further staged
  frames. Early kernel console lines are absent in wrapped rings, so their
  absence is not negative evidence.

## Ranked blockers (severity order)

1. **CONFIRMED — configuration never tested:** physical USERDATA is the pruned
   image; the byte-exact complete v68 image has never been booted. This is the
   highest-value untested variable because it is the only USERDATA tied to an
   observed lockscreen. The 20 GiB Heimdall transfer failed at 0%; no format or
   erase was performed.
2. **CONFIRMED (proximate) — content starvation:** all failing boots stop at
   3–6 presents with `dirty=0`; no SpringBoard-authored layer is ever staged.
   The framebuffer is idle, not broken.
3. **LIKELY — Stage 4/5:** SpringBoard's `bootstrap_check_in` of
   `com.apple.frontboard.systemappservices` and scene/cover-sheet creation have
   never been observed in any capture; this is the earliest uninstrumented
   boundary and the most direct explanation of #2, but it is a visibility gap,
   not a proven failure.
4. **LIKELY / UNVERIFIED — pruned-volume configuration/state:** 68 plists and
   4 executables were removed; setup/activation baking was in the plan but is
   not in the prune CI workflow. No removed daemon is individually proven
   causal — `IOMFB_FDR_Loader`, `mediaserverd`, `CommCenter`, `locationd` and
   `assertiond` are non-gating, while `containermanagerd` and
   `MobileGestaltHelper` ran even in the pruned boot.
5. **CONFIRMED (build provenance only) — exact v68 build not reproducible:**
   `ui_exact=true` removes `0453`–`0457` but the strict gate still requires
   them; v68 kernel hash has no manifest. Risk for future builds, not a cause
   of the current boots.
6. **UNVERIFIED / non-causal:** boot-time volume identity, exact failing call,
   possible partial write from the failed transfer, historical Mode-A
   NSException reason, touch, `sel 10`, duplicate-class warnings, `driverkitd`
   SIGKILL, IRT sampling, FBT truncation.

## Earliest point where progress stops

Last observed healthy point: kernel/platform init → launchd PID 1 → dyld
cache/libSystem/personas → backboardd surface `1080x2340 BGRA` → 6 presents /
60,652,800 B (`v=33000 sw=8 pr=6`) → all later heartbeats `dirty=0` with vsync
still firing. The earliest **unobserved** transition — where evidence stops,
not necessarily where behavior failed — is SpringBoard's FrontBoard service
publication and scene creation (v82 Stage 4/5). Rings wrap at the head, so
early console lines are absent rather than negative evidence.

## Minimal ordered remediation plan (not executed)

1. **CI-only:** add `0453`–`0457` to `SKIP-ALLOWLIST.txt` for the `ui_exact`
   configuration (or generate a hash-pinned v68 manifest) so the exact UI-path
   build can pass the strict gate. No physical effect.
2. **Requires explicit authorization:** write the byte-exact complete USERDATA
   image `5f2e2aa6…699b5` to USERDATA using the previously proven TWRP `dd`
   path (Heimdall cannot reliably transfer 20 GiB; it failed at 0%). Verify a
   read-only backup first, no Fastboot, no BOOT/SYSTEM/RECOVERY write.
3. One controlled boot, observe the physical screen, capture pstore immediately
   (≤10 min, no six-hour wait). Do not infer success from framebuffer counters.
4. If the lockscreen appears, freeze both artifacts and record the timestamp.
   If still Apple logo with a full ring and no SpringBoard/FrontBoard record,
   add a **bounded** Stage-4 logger for `bootstrap_check_in` / scene creation —
   not a speculative SpringBoard/UIKit patch.
5. Only then revisit pruned-service restoration one job at a time.

## Fastest safe next experiment (proposed only, NOT performed)

Authorized complete-USERDATA write via TWRP `dd` with a verified backup, then a
single boot and immediate read-only pstore pull. This directly distinguishes
"pruned USERDATA content/state" from "SpringBoard/FrontBoard defect" with the
accepted v68 BOOT held constant. No new patch, no long passive boot, no write
to any other partition. Do not use Smart Switch or any restore that rewrites
BOOT/RECOVERY.

## Launchd dependency graph and core-service audit (completed)

Evidence anchors: known-good launchd log
`/home/tejas/opencode-work/v73-userdata-evidence/0004e79f_launchd.log` (SHA
`051a4b0a…6931`, 449,343 B, 212 spawn events / 146 jobs); second log
`validation/physical-boot-test/20261125-ios-v68t-boot/host-logs/0004e76f_launchd.log`;
SpringBoard job plist
`…/host-logs/00029e50_com.apple.SpringBoard.plist` (SHA `4b7ba9f7…0130973`,
declares `com.apple.frontboard.systemappservices`); activation log
`…/host-logs/0004e89c_mobileactivationd.log.0` ("Activation State: Activated").

Edge tags: `[P]` proven by log/pstore, `[I]` inferred from plist/ordering,
`[U]` unverified.

```
00:00:04..08   keybag / usermanagerd / launchd_cache_loader / Early boot complete [P]
        |
        +--> runningboardd[26] ready 16:00:35.476, job-run 16:02:23.016 [P]
        +--> backboardd[57] ready 16:00:17.006, job-run 16:02:23.630 [P]
        +--> amfid[46] 16:00:19.772 [I code-sign]
        +--> configd[36], notifyd[91], cfprefsd, distnoted [I infra]
        +--> containermanagerd[65] 16:00:18.805 [I container paths]
        +--> mediaserverd[29] 16:00:17.500 [U no UI gate proven]
        |
        v
SpringBoard[27] spawned 16:00:14.568, job-run 16:02:23.622 [P]
        |
        +-- FrontBoardServices **inside SpringBoard** (no frontboardd daemon):
        |     "com.apple.frontboard.systemappservices" declared [P]
        |     bootstrap_check_in / service publication ........ [U]
        |     scene request / SBWindowScene / cover sheet ..... [U]
        |
        +-- late ipc(mach) spawns after SpringBoard check-in [P ordering]:
        |     cfprefsd 16:02:17.042, MobileGestaltHelper 16:02:27.630 [I],
        |     lsd 16:02:31.268 [I], securityd 16:02:47.371 [I],
        |     mobileactivationd 16:02:49.595 [I activation gate]
        |
        +--> SpringBoard-authored content -> backboardd present -> panel
              [P only in v68: 8 presents / 70,761,600 B + visual lockscreen]
```

Dead/non-gating branches `[P]`: `IOMFB_FDR_Loader` exits(1) at 16:02:22 before
SpringBoard check-in; `CommCenter` never spawned yet the accepted boot locked;
`assertiond` and `frontboardd` never appear (framework lives in SpringBoard);
`securityd sel 10`, `lsd` sandbox/CPU-monitor denials, `oscard`/wifi/commcenter
lookup failures are present in accepted boots too.

**Conclusion:** no daemon on the audited list is a confirmed blocker. SpringBoard
is the last node in a multi-daemon chain, and the only edge that is both
essential and unobserved is FrontBoard service publication / scene creation.
`Service stub created …` lines are outgoing lookups by the requester, so
SpringBoard having zero such lines says nothing about publication.

## Final classification summary

- **CONFIRMED BLOCKERS:** (1) current physical USERDATA is the untested pruned
  image; the complete original rebuild has never booted. (2) Proximate content
  starvation — 3–6 presents, then idle `dirty=0`, no SpringBoard-authored layer.
  (3) Reproducibility/provenance of exact-v68 build (CI-only risk).
- **LIKELY BLOCKERS:** (1) FrontBoard service publication / scene creation
  (unobserved). (2) Pruned-volume setup/activation/configuration state
  (unverified); no individual removed daemon is proven causal.
- **NON-BLOCKING ISSUES:** framebuffer driver, touch, security/AMFI/CS/IRT,
  sampler and FBT logging, duplicate-class warnings, `sel 10`, `driverkitd`
  SIGKILL, `IOMFB_FDR_Loader`/`watchdogd` exits, CommCenter/locationd/media
  lookups, ADT/CPU-match and allow-list documentation drift.
- **UNVERIFIED:** exact failing call; whether SpringBoard ever started in the
  latest wrapped rings; boot-time volume identity; partial write from the
  failed transfer; Mode-A NSException reason; setup/activation prefs in pruned
  volume; whether restoring the complete image restores the lockscreen.

## Post-audit pstore pull (2026-11-29, read-only)

Latest device pstore: `validation/physical-boot-test/20261129-post-audit-pstore/pmsg-ramoops-0.bin`,
16,372 B, SHA-256 `a0b7911cf64c261f08698063f24e19113878e91582e230b9cc76725c3cac3446`,
176 records, `clean=False` (wrapped at head). No FBT records, so this is the
accepted v68 kernel. Markers: 175 XNU, 1 `M30 UI: sb=26 bb=57 reason=none`,
3 `lsd`, 1 `containermanagerd`, 29 `backboardd`, 4 presents to
`v=21600 sw=5 pr=4 copied=40435200`, all heartbeats `dirty=0`, 32 `securityd
sel 10` rejections, 0 SpringBoard/SBERR/FrontBoard/NSException/CRASH/SMP.
`SWEET AMFI UC: lsd sel 6 … -> ok` and an `M30 IRT final: state=2` record are
present (the `0 -> 3` patch line was rotated out, as in the accepted v68 boot).

Interpretation: SpringBoard[26] and backboardd[57] were both alive at one
instant, the framebuffer composed only the initial 4 Apple-logo-equivalent
frames, then went idle with no authored layer. This is the same silent
starvation mode as the other failing boots and adds no evidence of a
SpringBoard crash or framebuffer fault. It does **not** change the ranked
blockers or the next experiment. The full 16 KB ring has no Stage-4 evidence.
