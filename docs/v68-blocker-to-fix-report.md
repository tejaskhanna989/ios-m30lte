# v68 blocker-to-fix report (7 workstreams)

Base: new-main after v67 (46814ee / 25a9d5c3). Hardware verified Exynos 7904
(6x Cortex-A53 + 2x Cortex-A73, `/proc/cpuinfo` parts 0xd03 x6 / 0xd09 x2;
DT board string "Samsung M30LTE SWA OPEN rev03 board based on EXYNOS7904").
No device reboot or flash was performed for v68.

## WS1 SPRINGBOARDUI

Binary evidence (20H392 DSC, extracted locally, not vendored):
- `SpringBoard` LC_LOADs `/System/Library/PrivateFrameworks/SpringBoardUI.framework/SpringBoardUI`.
- DSC importers of SpringBoardUI: SpringBoard, ControlCenterUI, CoverSheet,
  SiriUIActivation, SpotlightUI, AXSpringBoardServerInstance,
  Connectivity/Flashlight/OrientationLock modules, CheckerBoard.app,
  HomeCaptiveViewService.app.
- `+[SpringBoardUI load]` (0x1f0f10fe4) has two gates:
  1. BaseBoard function called with CFString `com.apple.springboard-ui.client`;
     if it returns nonzero, +load returns early (no probe, no assert).
  2. `w23 = (NSClassFromString("XCTestConfiguration") == nil)`; if a SearchUI
     class exists w23 is cleared; otherwise `handleFailureInMethod` raises
     NSInternalInconsistencyException (rdar://26143166).
- v67 patch 0442 now replays the literal retarget on the CS-bitmap fast path.

Remaining blocker (open): gate 1 identity is not yet pinned (BaseBoard
sub_18dd725bc is a wrapper around objc/Foundation calls; cache images carry no
entitlements and the device disconnected before we could read SpringBoard's
on-device code signature). Working hypothesis (labelled, unproven): on genuine
iOS, SpringBoard satisfies gate 1 (entitlement/process check), so the class
probe is never reached; our port passes only because 0426/0442 retarget the
literal. Next step: on a future authorized session, read SpringBoard's
entitlements from the device (no writes) and compare with
`com.apple.springboard-ui.client`. No assertion suppression was added.

## WS2 LAUNCHSERVICES

Known: store is `com.apple.LaunchServices-<schema>-v2.csstore` in the
`com.apple.lsd` container `Library/Caches`; `_LSDatabaseClean` is bounded and
progressing; seeding persists only via `setSeeded:` -> `setSeedingComplete:` ->
`_LSSaveImmediately`; interrupted boots restart seeding.

CI pre-seeding verdict: NOT VIABLE as-is. Seeding requires executing genuine
lsd against the assembled 20H392 root on a Darwin-capable host, and the
resulting csstore is schema- and content-bound to that exact rootfs tree. A
Linux GitHub runner cannot run lsd, and fabricating records is prohibited.
v67 visual: no lsd sampler lines in ~50 min (could be sampler budget or lsd
exit) - unresolved because the v67 pstore was lost. Remaining blocker: needs
a preserved pstore from a boot where lsd state can be read, or a Darwin CI
job that runs lsd for real.

## WS3 INSTALLD/XPC

Audited root assembly inputs (`tools/mkiosroot.sh`, `tools/m30lte-root-tweaks.py`):
tweaks already disable the panic-on-crash flag, remove CommCenter jobs, create
`/private/var/containers/{Bundle,Data/System,Shared/SystemGroup,Temp}`, skip
Setup and seed activation. No evidence in the repo ties the logo-stage stall to
an installd XPC reply stall, and the earlier investigation already ruled that
out as a root cause. Remaining blocker: cannot re-verify service registration
from a live boot without a preserved pstore; no code change made (a change
would be speculative).

## WS4 FILESYSTEM

`/private/var` containers are created by the root tweaks on the data volume;
HFSX assembly is `mkiosroot.sh` + tweaks. Prior conclusion stands: a missing
container was not the root cause. APFS-only semantics (xattrs, data
protection) cannot be fully reproduced on the HFSX image but no evidence
localizes the stall to them. No change made; blocker open pending pstore.

## WS5 AMFI/SANDBOX

v66 pstore IRT heartbeats: `state=3`, `csfail=7` constant, `csvok` progressing,
`xctest=1` (v67 aims to raise this). No AMFI denial of the sampled processes is
evidenced; enforcement was not weakened. No kernel change made (would be
speculative). Blocker: need a v68 pstore with the 0442/0445 fixes to compare
`xctest`, `csfail`, and crash records.

## WS6 SPRINGBOARD/BACKBOARDD

v66 captures: backboardd created surface id 2, 1080x2340, BGRA, 10,186,752 B
-> 0x0, FB selects all 0x0, `SWEET FB: display on`; SpringBoard sampled at
`waits 4/6`, backboardd 16. v67 visual (no pstore): SpringBoard `waits 8`,
backboardd `waits 28`, live AKS logging, no lsd lines, no lockscreen in ~50
min. Interpretation (guess): userspace is alive but parked waiting on each
other/LaunchServices; no panic. Remaining blocker: exact wait reason needs
symbolicated sampler PCs from a preserved pstore.

## WS7 PSTORE (fixed)

Root cause candidates: Linux persistent_ram hides a zone whose header violates
`size <= cap && start <= size`; our mirror could leave such counters (torn
header), which matches v67's empty `/sys/fs/pstore` in TWRP despite ramoops
attaching 0x8000@0x92400000. No /dev/mem exists in TWRP for a raw read.

Fix: `xnu/patches-minimal/0445-m30-pmsg-header-guard.patch`
- init: if signature is valid but cursors are impossible, reset start/size to 0
  (Linux cannot read that history anyway) instead of leaving the zone hidden.
- emit: clamp to the invariant and keep publishing size before start, so a
  reader never observes start > size.

Capture hardening: `tools/capture_pstore.sh` now checks the file is non-empty
first, saves the pstore listing and ramoops dmesg lines, hash-verifies the pull
against the on-device sha256, refuses to decode on mismatch, and never
overwrites an existing raw capture with an empty one.

Regression: `tools/test_m30_v68_pstore.py` (patch invariants, capture
fail-closed behaviour, C model of repair/wrap/torn-cursor). PASS.

## Integration status

- Kernel patches: 0442, 0443 (v67), 0445 (v68) - all apply cleanly to the
  pristine buildtree (verified with patch -p1).
- Builds/tests run through GitHub Actions (M30 BOOT pipeline).
- Preserved: v66 captures (35522c94..., 37a1738f...), v67 artifacts,
  origin/old-main.
- Success criterion remains the genuine iOS lockscreen on hardware; this
  report does NOT claim it.
