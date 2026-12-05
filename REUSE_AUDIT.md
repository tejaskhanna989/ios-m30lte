# HackiOS/Scion reuse audit — M30LTE iOS 26.5

Status: RESEARCH IN PROGRESS (2026-12-05). Host/CI only; no device operations.

## Baseline (must not change during audit)

- Repo: `tejaskhanna989/ios-m30lte`, branch `main`.
- HEAD at audit start: `c4e1032` (`TrustCache stub: define full API surface required by amfi.h/pmap_cs.h`).
- Pinned XNU: `xnu-12377.121.6` = iOS 26.5 / Darwin 25.5.0,
  commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`,
  tarball SHA256 `3898466e5f4ba16c6e2ea291987e097792349a0b34dda89191c4b5e8da29118c`.
- Device: Samsung Galaxy M30 SM-M305F (`m30lte`), Exynos 7904 / S5E7904
  (Cortex-A53/A73). Plain arm64; arm64e/PAC/SPTM/PPL/Exclaves/Tightbeam/AMCC
  disabled for M30LTE; SART/UAT/TrustCache/CoreEntitlements stubbed.
- CI: `macos-26`, Xcode 26.6, `SDKROOT=iphoneos`, host tools (mig/ctf/libsyscall)
  on macOS SDK, KDKROOT removed from target make commands, dtrace/CTF tools build
  skipped, `fix_sources_all.py` applies source fixes in one committed script.
- 39 core patches in workflow (count check); all apply cleanly to the pinned source.
- Current CI run under observation: `47494243722` (no result recorded yet here).
- Last verified physical milestone (historical, different XNU build): XNU reached
  a live framebuffer console then hung at `IOFindBSDRoot` — no rootfs exists.
- No IPSW / rootfs assets in repo. No Apple binaries to be committed.

## Candidate projects under audit

1. `Scion-Project/scion-kernel`
2. `Scion-Project/xnu`
3. `Scion-Project/scion-installer`
4. `ElfariaKensington/a21s-ios27`
5. `oosexgang/hakios-xnu-kernel`
6. `hackiosx` kernel/userland (full repo names to be resolved)

## Compatibility matrix (to fill from subagent findings)

Legend: DIRECT = reusable as-is; ADAPT = reusable with changes;
HW = hardware-specific, cannot reuse; N/A = no evidence.

| Capability | Best source + exact commit | Status | M30LTE adaptation needed |
|---|---|---|---|
| XNU base / version | | | must stay 12377.121.6 (iOS 26.5) |
| ARM64 build infra | | | |
| Platform abstraction / board config | | | |
| Loader / boot handoff | | | Android bootloader, not iBoot |
| Device-tree / ADT handling | | | |
| Physical memory discovery | | | |
| GIC / timers / SMP | | | GICv2 on Exynos 7904 |
| Framebuffer / serial console | | | |
| GPU / CoreAnimation | | | |
| Storage / APFS | | | userdata partition |
| Darwin userland init | | | |
| SpringBoard / LaunchServices | | | |
| Linker symbol fixes | | | |
| Licensing / dependencies | | | |

## Deliverables checklist

- [ ] Best reusable upstream project + exact commit
- [ ] Reusable kernel components (exact file paths)
- [ ] Reusable userland tools (exact file paths)
- [ ] M30LTE-specific components still required
- [ ] Exact compatibility problems
- [ ] Proposed integration architecture
- [ ] CI build evidence (experimental workflow/branch)
- [ ] Estimated reduction in duplicated work

## Safety boundaries

Host and CI work only. No physical device connection, flashing, rebooting,
partition writes, or backup replacement. User-supplied legally obtained IPSW
only; no downloading/redistributing/committing Apple binaries.
