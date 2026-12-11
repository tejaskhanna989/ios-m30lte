# M30 U-Boot Hardware Readiness

Rewritten 2026-12-11 by the source audit (see `M30_UBOOT_SOURCE_AUDIT.md`).
The previous version of this document described nodes and functions that do
not exist in this tree; those claims are removed and regression-tested
against. **No subsystem is hardware-verified. This port must not be
described as hardware-ready.**

Levels: **implemented** = source exists and compiles in CI.
**source-verified** = value transcribed from the pinned exact-model vendor
kernel source and recorded in `M30_EVIDENCE_MANIFEST.md` (`physically_measured`
is false for every record). **hardware-verified** = exercised on a device —
true for nothing below.

| Subsystem | Implemented (source-level) | Source-verified | Hardware-verified | Blocking unknown |
|---|---|---|---|---|
| Board glue | `m30lte.c`: `checkboard`, LMB staging buffer, `fastboot_bootcmd` default, `get_uart_clk()` stub | DTS compatibles only | No | `UBOOT_ENTRY_ADDRESS`, `ENTRY_EL_CACHE_STATE` |
| DRAM | Two DTS banks `0x80000000+0x3DA00000`, `0xC0000000+0x40000000`; `CONFIG_NR_DRAM_BANKS=2` | Vendor DTS banks | No | `DRAM_POST_SBOOT_MAP`, `PAYLOAD_NON_OVERLAP` |
| Timer | `arm,armv8-timer` node, `CONFIG_COUNTER_FREQUENCY=26000000`, `CONFIG_ARMV8_CNTFRQ_BROKEN=y` | Oscillator 26 MHz declaration | No | `CNTFRQ_EL0_RUNTIME` |
| UART | `serial@13820000` (`samsung,exynos-uart`, binding added by patch); debug UART at `0x13820000`, clock = oscillator value explicitly **not** a measured UART clock | Vendor node/pins | No | Clock controller binding missing upstream |
| Pinctrl | `m30lte_pinctrl.c` for `samsung,exynos7885-pinctrl`: only `uart2-bus` (ctrl 0) and `sd0-*` eMMC groups (ctrl 2); all other states `-EOPNOTSUPP` | Controller bases, pin names, function/pull/drive values | No | Any other bank/state |
| PMU | Upstream `exynos-pmu` binding extended to `samsung,exynos7885-pmu` by patch; DTS `system-controller@11c80000` | Vendor PMU node | No | Reset/power sequencing (no reset IDs added) |
| Reset | `m30lte_reset.c` provider shape, no `.of_match`, every op `-EOPNOTSUPP` | — | No | `VENDOR_USB_RESETS` and all reset IDs |
| eMMC | `dwmmc0@13500000` (`samsung,exynos-dw-mshc`), `status = "okay"`; Samsung 4-cell timing transcribed, `FINE_DRIVE != 0` rejected `-EOPNOTSUPP` by the patch; writes disabled in defconfig | Controller regs, timing cells, pinmux groups | No | Clocks/supplies absent from DTS; HS200/HS400/CMDQ capability flags are vendor declarations, not implemented modes |
| USB controller | `usb@13600000` + DWC3 inventory in DTS, **`status = "disabled"`**; generic gadget/Fastboot compiles but is unreachable | Vendor node inventory | No | Clocks, resets, regulators, pinctrl — all UNKNOWN |
| USB PHY | `phy@135D0000` inventory, **`status = "disabled"`**; `m30lte_usb_phy.c` every op `-EOPNOTSUPP`; no donor variant selected | Vendor PHY register inventory | No | Verified Exynos7904 PHY implementation does not exist |
| GIC | `interrupt-controller@12301000` (`arm,cortex-a15-gic`) | Vendor node | No | Runtime GIC state after S-Boot |
| RAM payload path | `m30lte_ram_boot_cmd.c` (`m30lte_ram_boot`): range/bank/magic checks, then `hakios load fastboot` → `hakios boot`; fails closed otherwise | HakiOS container formats (shared) | No | `SBOOT_IMAGE_FORMAT`, `SBOOT_RAM_BOOT_ROUTE`, `PAYLOAD_NON_OVERLAP` |
| S-Boot image check | `m30lte_image_check.c`: rejects all formats/addresses/policies | — (gate) | No | `SBOOT_IMAGE_FORMAT`, `SECURE_BOOT_POLICY`, `UBOOT_ENTRY_ADDRESS` |
| HakiOS handoff | Shared `hakios` cmd: HKUB/XNUP/loader from RAM/fastboot; `PAYLOAD_BASE 0xF0000000` design value | Shared design constants | No | Overlap with actual post-S-Boot reservations |
| Build | `build-m30lte.sh` + `m30-uboot-ci.yml`: reproducible AArch64 build in CI, SHA-256 artifact | Pinned U-Boot `ece349a…` | n/a | — |

## CI-verified (2026-12-11, run 48774753339)

- Host checks: scaffold, evidence gate (53 records, 7 prohibitions),
  overlay validation, shell syntax.
- Full unit suite in `uboot-m30lte/tests/` (board/DTS/config structure,
  host-compiled C harnesses for RAM ranges and pinmux bitfields, `pack.py`
  rejection cases, evidence-gate negatives, nine-UNKNOWN consistency,
  storage-write absence).
- Reproducible AArch64 build of the pinned U-Boot plus board patch;
  `u-boot.bin` AArch64 header and SHA-256 verified; artifact uploaded
  (source-level only, explicitly not a release and not flashable).

Two compile bugs the build caught on first run (invalid hyphenated command
name; U-Boot dummy `<stdint.h>`) are fixed — evidence that this CI job was
necessary.

## Exact blockers to any boot attempt

1. No authorized CI firmware input → no real S-Boot Ghidra evidence
   (`M30_SBOOT_CI_INPUT.md`). Blocks promoting any of the nine UNKNOWNs.
2. The nine UNKNOWN records in `M30_EVIDENCE_MANIFEST.md`:
   `SBOOT_IMAGE_FORMAT`, `SBOOT_RAM_BOOT_ROUTE`, `DRAM_POST_SBOOT_MAP`,
   `ENTRY_EL_CACHE_STATE`, `SECURE_BOOT_POLICY`, `PAYLOAD_NON_OVERLAP`,
   `UBOOT_ENTRY_ADDRESS`, `CNTFRQ_EL0_RUNTIME`, `VENDOR_USB_RESETS`
   (all still `UNKNOWN`, value `null`, `safe_for_implementation=false`).
3. No verified Exynos7904 clock or USB PHY implementation; USB nodes
   therefore disabled. Fastboot transport cannot function.
4. eMMC clocks/supplies absent; controller timing path rejects non-zero
   `FINE_DRIVE`. Storage is read-path-only in configuration, and should not
   be probed on hardware until clocks are verified.
5. UART source clock unverified (oscillator value only); console baud
   cannot be trusted off-debug.
6. F13/F14 open items in `M30_UBOOT_SOURCE_AUDIT.md` (NULL Fastboot
   dispatchers, env override of `fastboot_bootcmd`) need pinned-source
   review before any transport is enabled.

## What this port is, today

A fail-closed, source-level U-Boot implementation for SM-M305F that compiles
reproducibly in CI, refuses every unverified format/address/policy, exposes
no storage-write path, and keeps unsupported hardware explicitly
unsupported. It is not bootable evidence and must not be flashed.
