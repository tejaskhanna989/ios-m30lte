# iOS-M30LTE

A production workspace for bringing an XNU-based iOS-derived system to the **Samsung Galaxy M30 SM-M305F (`m30lte`, Exynos 7904 / S5E7904)**.

This repository is deliberately honest: it contains offline/source-level implementation, reproducible build inputs, tests, and bootloader scaffolding. It **does not claim a physical M30 boot**, secure-boot bypass, RAM-boot capability, verified hardware values, rootfs/launchd/springboard success, or no-write loader reachability.

## Target

- Device: Samsung Galaxy M30 LTE, **SM-M305F**
- Codename: `m30lte`
- SoC: **Exynos 7904 / S5E7904**, ARM64
- Stock bootloader: **Samsung S-Boot**; preserved, not bypassed
- Current target: first reachable XNU handoff, then later BSD/framebuffer/root work

## Repository layout

```text
arch/, kernel/, tools/, workbench/   HakiOS loader, XNU ordered patches, tests, XNUP tools
xnu/                                 Apple XNU xnu-12377.121.6 assembled source + build tree
xnu-deps/, theos/                    locally reproducible XNU host dependencies/toolchain state
m30lte/                              m30lte loader board package, provenance, hardware ledger
kernel-patches/                      standalone Qualcomm-free/QEMU/kalloc patches + verification docs
uboot-m30lte/                               M30LTE U-Boot scaffold + attributed shared HakiOS U-Boot code
.github/workflows/                   build/release automation; no release has run
docs/                                boot process, roadmap, phase5 verification, upstream attribution
LICENSES/, NOTICE.md, LICENSE        upstream attribution and licenses
```

There is **one Git repository at this root** and no nested Git repositories or submodules in the production tree. Historical material and donor references remain in the old `~/Projects/m30lte-ios/` archive until separately reviewed; no active build or test depends on that directory.

## Authoritative components

- Apple XNU: `xnu-12377.121.6`, commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`
- HakiOS base: commit `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`
- Assembled XNU tree: `e540854bfbadcb12d3107c9b68abae1615d174cb`
- U-Boot shared infrastructure: pinned `v2026.07` / `ece349ade2973e220f524ce59e59711cc919263f`, attributed under `uboot-m30lte/shared/`

M30LTE machine work includes GICv2 source, PSCI scaffolding, `mach.development.m30lte`, `M30LTE.h`, board registration, and the loader-side physical handoff. XNUP conversion (`tools/mkxnup.py`) converts the historical `M30LTXNU` payload format to the loader's `XNUP` format and is tested with synthetic/real-XNU inputs. None of this proves a physical M30 boot.

## Verified baseline

```text
mach.development.m30lte
size:       18436816 bytes
undefined:  0
SHA-256:    4279eb8f8ac8dc34e0109c48f59642ec5383483198e7f6d4cf9452baacdc4aa6
```

The artifact is preserved locally in `xnu/BUILD/obj/` and ignored as generated data. Rebuilds use fixed `KERNEL_BUILD_DATE`, `KERNEL_BUILD_OBJROOT`, `KERNEL_BUILDER`, `KERNEL_BUILD_CONFIG`, `KCONFIG_FRAGMENTS='hakios qemu qualcomm-free'`, `MACHINE_CONFIG=M30LTE`, `KERNEL_CONFIG=DEVELOPMENT`, `ARCH_CONFIG=ARM64`, `XNU_ARCH=arm64`, `XNU_CLANG_DIR=/usr/bin`, `TOOLCHAIN=cctools`, and the same pinned checkout/user/inputs.

## Verification / tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 workbench/m30lte_test.py
PYTHONDONTWRITEBYTECODE=1 python3 workbench/mkxnup_test.py
PYTHONDONTWRITEBYTECODE=1 python3 workbench/maintainers_test.py
HAKIOS_DEVICES=$PWD python3 tools/boards.py check
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/check-scaffold.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v
bash -n uboot-m30lte/scripts/build-m30lte.sh
```

The U-Boot build wrapper intentionally fails closed until a verified `uboot-m30lte/profiles/samsung/m30lte/profile.env`, `m30lte_defconfig`, board DTS, DRAM map, secure-boot-compatible RAM-boot route, and hardware evidence exist.

## Unfinished/blocked work

- No verified Samsung S-Boot **no-write RAM-boot** route; no secure-boot bypass.
- No M30-specific U-Boot defconfig, DTB, DRAM map, driver set, or board hardware verification.
- No verified runtime `PAYLOAD_BASE` reservation, U-Boot `hakios` transport, `bootefi`, XNUP handoff, or S-Boot acceptance.
- No verified physical M30 `CNTFRQ_EL0`, GIC register block, PSCI behavior, CPU topology, memory map, framebuffer, eMMC, panel/touch, ADT, `memSize`, or rootfs.
- `m30lte` board `features = <>;` — no M30 hardware feature is enabled.
- No physical boot, flashing, erase, format, repartition, BOOT backup, partition access, or device operation is authorized by this repository.

Hardware facts are classified in `m30lte/PROVENANCE.md` and `m30lte/HARDWARE.md`. Historical M30LTXNU/XNU-8796 evidence is archived, not silently promoted into the XNU-12377 port.

## Releases

`.github/workflows/uboot-m30lte-release.yml` builds reproducible U-Boot artifacts + `SHA256SUMS` and targets versioned `m30lte-uboot-v*` releases in `tejaskhanna989/ios-m30lte`, gated by `M30_UBOOT_RELEASE_VERIFIED=true`. No workflow run, tag, release, commit, or push is part of this consolidation.

## Licensing

Project license: `LICENSE`. Upstream HakiOS/Apple license notices: `LICENSES/`, `NOTICE.md`, `xnu/APPLE_LICENSE`, and `docs/upstream/`. Donor/reference sources were used only as evidence; no donor hardware values were promoted to verified M30 values.
