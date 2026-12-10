# `m30lte` — Samsung Galaxy M30 SM-M305F

## Target

- **Device:** Samsung Galaxy M30 LTE, **SM-M305F**
- **Codename:** `m30lte`
- **SoC:** Samsung **Exynos 7904 / S5E7904**
- **Architecture:** **ARM64**
- **Genuine target:** native bare-metal XNU/Darwin iOS, not Android-hosted iOS,
  a fake iOS interface, or reuse of another phone's hardware configuration.

## Current state

This directory is an **isolated, disabled board skeleton**, not a working M30
port. `board.dts` names the board and sets `features = <>;`. `soc.dtsi` contains
no invented register map. No M30 hardware driver is registered or activated.

Hardware facts are recorded in [HARDWARE.md](HARDWARE.md), classified as
**VERIFIED**, **UNVERIFIED**, or **UNKNOWN**. No physical testing was performed.

## Foundation

The intended independent foundation is Apple XNU **`xnu-12377.121.6`**, commit
`ac9718fb1af618d5ce8678d0dc6e8a58f252216f`, matching HakiOS **XNU 12377.121.6**.

Reusable HakiOS techniques under consideration include its XNU overlay + ordered
patch series, Linux/macOS build infrastructure, generated board tables, verified
round-trip checks, syntax checks, kernel build, host tests, QEMU tests, generic
ARM64 + GICv3/PSCI infrastructure, loader + `boot_args` + Apple device-tree
handoff, XNUP/HKUB packaging, framebuffer/memory/cache + pmap building blocks,
conditional driver registration, APFS/ramfs + Darwin userspace/rootfs tools,
and checkpoint + `cpus=1` debugging. These are **architecture references, not
enabled M30 support**.

Not carried over for M30: Qualcomm-specific hardware, MediaTek-specific hardware,
A5XELTE, HEROLTE, SWEET, SM7325, MT6768, other-device register/address/pin/
interrupt/clock/memory maps, Qualcomm/MediaTek drivers, firmware, profiles,
userland assumptions, or tests that imply hardware verification. The inherited
`old-main/` iOS 16.7.16 XNU `xnu-8796.141.3` implementation is preserved and
not reused indiscriminately.

## Verification status

Patch application, syntax validation, kernel compilation, host tests, QEMU tests,
and physical M30 tests are separate. No physical testing or publication is part
of this foundation. No GIC, PSCI, secondary CPU startup, eMMC, framebuffer,
touchscreen, or other M30 hardware is claimed.

## Upstream attribution

HakiOS and XNU source + patch-stack infrastructure retain upstream license
notices. References: `references/hakios-xnu-kernel`, HakiOS commit
`e72c3edd61e1fde30a1588fabdfb6c00b97b861e`; Apple `apple-oss-distributions/xnu`;
`NOTICE`, `LICENSES`, and source headers in retained upstream components.
