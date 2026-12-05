# HackiOS/Scion reuse audit — M30LTE iOS 26.5

Status: PHASE 1 COMPLETE (2026-12-05). All project file work is in
`~/Projects/m30lte-ios`. Host/CI only; no device operations.

## Baseline (must not change during audit)

- Repo: `tejaskhanna989/ios-m30lte`, branch `main`, HEAD `e50e023`
  (`REUSE_AUDIT.md: baseline and compatibility matrix skeleton`).
  Working copy: `~/Projects/m30lte-ios` (git metadata repaired 2026-12-05;
  old corrupt `.git` preserved as `.git.corrupt-backup`, pre-repair status in
  `LOCAL_STATUS_BEFORE_GIT_REPAIR.txt`).
- Pinned XNU: `xnu-12377.121.6` = iOS 26.5 / Darwin 25.5.0,
  commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.
- Device: Samsung Galaxy M30 SM-M305F (`m30lte`), Exynos 7904 / S5E7904
  (Cortex-A53/A73). Plain arm64; arm64e/PAC/SPTM/PPL/Exclaves/Tightbeam/AMCC
  disabled; SART/UAT/TrustCache/CoreEntitlements stubbed.
- CI: `macos-26`, Xcode 26.6, `SDKROOT=iphoneos`, host tools on macOS SDK,
  KDKROOT removed from target make commands, dtrace/CTF tools build skipped.
- Current CI run: `47494243722` (result pending at time of writing).
- Historical physical milestone: XNU reached a live framebuffer console, then
  hung at `IOFindBSDRoot` — no rootfs exists in repo.
- No IPSW / rootfs assets. No Apple binaries to be committed.

## Best reusable upstream projects (exact commits)

1. **`oosexgang/hakios-xnu-kernel`** `common` @
   `e72c3edd61e1fde30a1588fabdfb6c00b97b861e` (2026-12-03). Exact XNU base
   (`kernel/UPSTREAM` pins `xnu-12377.121.6`/`ac9718fb…`). Best *generic*
   ARM64 build/loader/userland infrastructure. Not a Scion fork.
2. **`Scion-Project/scion-kernel`** `main` @
   `8accc9ca1095c0b8cae5fc41e2b40e08a94bf51a` (2026-12-03). Fork of hakiOS;
   closest Samsung/Exynos (9810) integration and installer safety patterns.
3. **`Scion-Project/xnu`** branch `scion/xnu-12377` @
   `7255b6a8d918822ebf2a997121cb4f1f5da51f5f` (2026-12-03). Pristine mirror
   branch `rel/xnu-12377` @ `ac9718fb…` = our exact pin. `scion/xnu-12377` is
   a non-Apple-ARM64 port of the same base (473 files changed).
4. **`dipa-studio/ios-sweet`** `main` @
   `45263bee51df4a0f55cdf9c649af886399488ddb` (2026-10-23). Direct ancestor
   of M30's `sweet-*` patches and several tools (`tools/adt.py` and
   `tools/check-exports.py` are byte-identical).
5. **`starbite-project/starbite`** `main` @
   `75176551f3234c4e662d04da6e81f5918dbff621` (2026-11-23). `xnu/series-12377/`
   has 40 identical patch filenames to our set (rebased/trimmed variants),
   targets the same XNU 12377.121.6.
6. **`Scion-Project/scion-installer`** `main` @
   `fbf7f70ca673cd4dfce3fce45b09f83b57de7f4d` (2026-11-28). Installer/
   partition-safety patterns only.
7. `pixios-project/pixelios-kernel` `b5baf08296fd2f778cddb798d61a305017e4b41e`
   + `pixelios-userland` `d87f008bbfce4845032299dbaf81dad7bbbaedf0` — best
   written userland audit docs.

**Not found:** `ElfariaKensington/a21s-ios27` (404/deleted/private).
**No literal `hackiosx` repo/user/org exists** — likely means hakiOS family.

## Compatibility matrix

Legend: DIRECT = reusable as-is; ADAPT = reusable with changes;
HW = hardware-specific, cannot reuse; ? = evidence pending.

| Capability | Best source + exact commit | Status | M30LTE adaptation needed |
|---|---|---|---|
| XNU base / version | `Scion-Project/xnu` `rel/xnu-12377` `ac9718fb…`; hakiOS `kernel/UPSTREAM` | DIRECT (mirror) | must stay 12377.121.6 |
| ARM64 build infra | hakiOS `kernel/env.sh`, `kernel/patches/0001-0007`, `kernel/overlay/`; Scion `tools/ios27/dxb-ios.patch`, `dxb-common.sh`, `firehose-ios.py` | ADAPT | KDK-free path not proven upstream; our KDKROOT removal is ahead |
| Platform abstraction / board config | Scion `pexpert/pexpert/arm64/board_config.h`, `A5XELTE.h` (GICv2); `config/MASTER.arm64.a5xelte` | ADAPT | M30LTE.h/GICv2 map already exists; reuse shape only |
| Loader / boot handoff | hakiOS `arch/arm64/boot/src/*`, `kernel/loader_return.c`, `init/stage0.c`; ios-sweet `shim/*` | ADAPT | Android bootloader, not iBoot; our `kexec_loader.c` exists |
| Device-tree / ADT | Scion `tools/ios27/mkadt_starlte.py`; `tools/adt-extra-ram.py`; ios-sweet `tools/adt.py` (byte-identical to ours) | DIRECT/ADAPT | rebase ADT to Exynos 7904 addresses |
| Physical memory discovery | Scion `xnuloader/platforms/starlte.c`, `tools/ios27/adt-extra-ram.py`; hakiOS `arch/arm64/kernel/generic_arm64_support.c` | ADAPT | M30 RAM map 0x80000000/0x3d900000 |
| GIC / timers / SMP | Scion `0096-a5xelte-commpage-llsc`, `0099-a5xelte-architected-timer`, `0208/0218-*-smp`; hakiOS `gic_v3_irq.c`, `psci_smp.c`, `arm_timer.c` | ADAPT | GICv2 (0x12301000/0x12302000), Cortex-A53/A73 |
| Framebuffer / serial console | ios-sweet `0003/0010/0090`, hakiOS `MiniIOMobileFramebuffer.cpp`, `ramfb.c`, `console.c`; our `0003-sweet-framebuffer-serial-console.patch` | DIRECT/ADAPT | 1080x2340 @ 0xEC000000 already implemented |
| GPU / CoreAnimation | hakiOS `StarbiteMali.cpp`, `StarbiteAccelerator.cpp` (Scion) | HW | Adreno/Mali-G72; cannot reuse on Exynos 7904 |
| Storage / APFS | hakiOS `tools/apfs/mkapfs.py`, `mkvarapfs.py`, `check-image.sh`, `fs/apfs/*`; Scion `tools/apfs/mkapfs.py`, `tools/gpt-plan.py` | DIRECT (host tooling) | root into existing `userdata` partition |
| Darwin userland init | hakiOS `darwin/userland/root26-darwin.sh`, `inj26.sh`, `mkimage26.py`, `init/*`; scion `userland/build.sh` | ADAPT | iOS 26.5 offsets/HMACs, launchd jobs |
| SpringBoard / LaunchServices | hakiOS `mkimage26.py` (Darwin plists → LaunchDaemons), injection dylibs; scion `tools/mk-jb.sh` | ADAPT | build-specific pins must be regenerated |
| Procursus/bootstrap | hakiOS `components/tweaks/tools/mk-jb.sh`; scion `tools/mk-jb.sh` (SHA-pinned) | ADAPT | `/var/jb` layout vs userdata partition |
| Linker symbol fixes | see dedicated section below | ? | root cause identified; fix pending |
| Licensing | hakiOS tools MIT, XNU-derived APSL-2.0; scion kernel APSL-2.0 + MIT/MIT-0; ios-sweet MIT; starbite drivers GPL-2.0-only | — | keep GPL drivers as reference only |

## Critical linker finding (from Scion audit, to be validated)

In the pinned XNU `osfmk/conf/files.arm64`:
- `osfmk/arm/arm_init.c optional config_pmap_ppl`
- `osfmk/arm64/arm_vm_init.c optional config_pmap_ppl`
- `osfmk/arm64/start.s optional nos_arm_asm config_pmap_ppl`

Our `1021-m30lte-disable-ppl.patch` removes `options CONFIG_PMAP_PPL` from
`config/MASTER`, so those translation units are never built — which explains
undefined `vm_kernel_builtinkmod_text{,_end}`, `vm_last_phys`,
`xcall_ack_timeout_abstime`, `sysctl_vm_footprint_suspend` even though
non-SPTM definitions exist in those files. Correct fix: keep the TUs compiled
and guard only PPL-specific bodies; do NOT add no-op stubs. A follow-up audit
is validating exact gating lines and the smallest upstream-proven fix.

## Userland / IPSW findings

- No repo ships Apple binaries; both hakiOS and Scion use user-supplied IPSWs
  and fetch AEA keys at build time from Apple's key service. `a21s-ios27` is
  unavailable — contributes nothing.
- Directly reusable: hakiOS `darwin/tools/unpack.sh`, `mkvarskel.py`,
  `select-system.py`, `tools/apfs/*`, `darwin/tools/mkimage26.py`,
  `darwin/userland/*`, `bench`, `darwin/tools/darwin-write.py`; Scion
  `tools/ios27/s9/fetch-apple-inputs.sh`, `tools/gpt-plan.py`,
  `universal/scion-install.sh`.
- The `IOFindBSDRoot` hang is a missing-rootfs problem, not a kernel defect.
  None of the audited repos contains an IPSW/rootfs; user must supply one.

## Proposed integration architecture (provisional)

1. Keep the pinned XNU + 39-patch M30LTE set; do not switch to Scion's XNU fork.
2. Fix PPL TU gating first (smallest evidence-backed link fix).
3. Import hakiOS userland tooling as *separate* `tools/reuse/` scripts (no
   Apple blobs), parameterised for iOS 26.5 build 25F71 and Exynos 7904.
4. Use Scion's partition-safety + dry-run patterns for any future userdata work.
5. Experimental branch/workflow only; merge demonstrated improvements to main.

## Deliverables checklist

- [x] Best reusable upstream project + exact commit
- [x] Reusable kernel components (exact file paths)
- [x] Reusable userland tools (exact file paths)
- [x] M30LTE-specific components still required
- [x] Exact compatibility problems
- [x] Proposed integration architecture
- [ ] CI build evidence (experimental workflow/branch)
- [ ] Estimated reduction in duplicated work (pending full matrix validation)

## Safety boundaries

Host and CI work only. No physical device connection, flashing, rebooting,
partition writes, or backup replacement. User-supplied legally obtained IPSW
only; no downloading/redistributing/committing Apple binaries.

## Phase 4/5: evidence-backed PPL gating fix (experimental branch)

Validated by the linker-focused audit against the pristine pinned mirror
`Scion-Project/xnu @ ac9718fb1af618d5ce8678d0dc6e8a58f252216f`,
`osfmk/conf/files.arm64`:

```
53: osfmk/arm/arm_init.c                optional config_pmap_ppl
54: osfmk/arm64/arm_vm_init.c           optional config_pmap_ppl
65: osfmk/arm64/start.s                 optional nos_arm_asm config_pmap_ppl
```

Patch `1021-m30lte-disable-ppl.patch` wrapped `options CONFIG_PMAP_PPL` in
`#ifndef SOC_CONFIG_m30lte`, so those three translation units were never
selected. Their provider globals therefore vanished:
- `osfmk/arm64/arm_vm_init.c:97-119`: `vm_kext_base`, `vm_kernel_stext`,
  `vm_kernel_slide`, `vm_kernel_slid_base`, `vm_kernel_builtinkmod_text{, _end}`
- `osfmk/arm/arm_init.c:154`: `xcall_ack_timeout_abstime`

`vm_last_phys` (non-SPTM `osfmk/arm/pmap/pmap.c:498`) and
`sysctl_vm_footprint_suspend` (`bsd/vm/vm_unix.c:3098`, file marked `standard`)
are NOT removed by 1021; their earlier undefined-symbol reports came from an
incomplete build state, not from this gate.

Upstream proof (same XNU pin): `Scion-Project/xnu @
03ac856a76f258760e66d505b23bd0e0a8c69b7b` (`scion/xnu-12377`) builds Exynos
9810 with `CONFIG_PMAP_PPL` enabled and guards PPL bodies by board macro
instead of dropping the TU.

**Fix applied on `reuse-experimental`:** skip patch 1021 in the workflow
(patch count 39 -> 38); keep all PPL-body guards/stubs (1016/1017/1017b/1018/
1022). No no-op stubs for `vm_kernel_*`/`xcall_*` — the real definitions
return with the TUs.

CI evidence:
- main run `47494243722`: TrustCache stub worked; kernel compile progressed
  much further and stopped at `CodeSignature/Entitlements.h` missing in
  `bsd/net/necp_client.c:79` (and `bsd/kern/kern_exec.c:190`). Both files only
  include it; no declarations used. Fix: empty stub at
  `EXTERNAL_HEADERS/CodeSignature/Entitlements.h` added to
  `tools/fix_sources_all.py`.
- experimental run `47495332338`: first build with both the CodeSignature
  stub and PPL gating fix. Result pending.

Do not merge to main until this run is green.

### CI iteration log (experimental branch)

- `47495332338` (CodeSignature stub + PPL gating fix): FAILED.
  `bsd/net/necp_client.c:12241: error: use of undeclared identifier
  'kCSWebBrowserNetworkEntitlement'` — the empty CodeSignature stub was
  insufficient; XNU also consumes `kCSWebBrowser*` entitlement-name constants
  there and in `bsd/kern/kern_exec.c`. Fix: define the four constants in the
  stub (`tools/fix_sources_all.py`, commit `<<pending>>`).
- `47496457514`: rerun with the constants fix. Result pending.
