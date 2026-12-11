# M30LTE U-Boot port — implementation and status

**Target:** Samsung Galaxy M30 SM-M305F (`m30lte`), Exynos 7904 / S5E7904, ARM64, S-Boot primary bootloader.

**Status: SOURCE-LEVEL IMPLEMENTATION.** This tree compiles an M30-labelled U-Boot and passes host-side structural tests. It does **not** prove that S-Boot accepts the image, that U-Boot executes on SM-M305F, that USB Fastboot enumerates, that a payload is valid, or that iOS boots. No phone was accessed; nothing was flashed; no partition was read or written.

This document builds on `BOOT_CHAIN_INVESTIGATION.md`, `EXYNOS7904_UPSTREAM_AUDIT.md` and `M30_EVIDENCE_MANIFEST.md`.

---

## 1. Architecture

```text
Samsung S-Boot (untouched, secure boot intact)
  -> U-Boot v2026.07 / ece349ade...
       generic Exynos mobile handoff (board/samsung/exynos-mobile/)
         previous-stage FDT, DRAM banks, timer, fastboot buffer
       + M30 source-level glue (board/samsung/m30lte/m30lte.c)
         checkboard, source-only clock fallback, LMB payload staging
       + M30 DTS (exynos7904-m30lte.dts)
       + generic drivers actually bound: GICv2, ARM timer, S5P debug UART
       + eMMC DWMMC binding + verified pinmux/timing transcription; no working clock provider
       + generic drivers compiled but NOT bound: DWC3 gadget, HakiOS PHY
       + shared HakiOS: cmd/hakios, EFI loader handoff, board/hakios.env
           -> loader.efi -> XNUP payload (kernel/ramdisk/cmdline/adt/physical/memsize)
```

The generic Exynos mobile code is **reused, not duplicated**. The M30 patch only adds a Kconfig symbol and one `libs-y` line so the M30 glue is linked into the existing Exynos mobile board. No A30, A40s, Exynos7870, jackpotlte or Exynos850 board configuration is used as M30 configuration.

### File layout

```text
profiles/samsung/m30lte/profile.env                       buildable source-level profile
profiles/samsung/m30lte/u-boot/files/
  configs/m30lte_defconfig                                M30 target configuration
  dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts     M30 source-level DTS
  board/samsung/m30lte/{Kconfig,Makefile,m30lte.c}        M30-specific glue
patches/m30lte/0001-m30lte-board.patch                    board-hook patch for pinned U-Boot
scripts/verify-m30-evidence.py                            evidence gate
scripts/m30_board.py                                      host-side structural checks
scripts/validate-m30-board.py                             validation CLI
scripts/build-m30lte.sh                                   gated build wrapper
tests/test_m30_evidence.py, tests/test_m30_board.py       host tests
Documentation/M30_EVIDENCE_MANIFEST.md                    evidence contract
Documentation/M30_PORT.md                                 this document
```

Shared HakiOS code under `shared/` is an attributed, pinned copy; it is not modified by the M30 port except through the overlay copied by `shared/u-boot/apply.sh`.

---

## 2. Subsystem implementation status

| Subsystem | Status | Implemented | Not implemented / blocked |
|---|---|---|---|
| Clock / reset | **ADAPTABLE (partial)** | `get_uart_clk()` returns the vendor-declared 26 MHz oscillator for debug UART only; a source-level `oscclk` `fixed-clock` (26000000 Hz) is included; no CMU register table is copied | No Exynos7904 CMU driver, no verified PLL/gate/mux/divider initialization, no verified UART/MMC peripheral clock source; reset requests return `-EOPNOTSUPP` |
| PMU / reset | **ADAPTABLE (partial)** | Existing `exynos-pmu` accepts `samsung,exynos7885-pmu`; M30 `system-controller@11c80000` node uses vendor `reg` + `syscon`; `m30lte_reset` UCLASS_RESET component registered but rejects every operation; no reset vector or power-domain sequencing added | Verified PMU register-write sequences, reset IDs, peripheral reset lines, power domains and reset trigger values remain UNKNOWN; no PSCI reset claimed |
| Pinctrl | ADAPTABLE (partial) | `m30lte_pinctrl` binds `samsung,exynos7885-pinctrl`; source-level controller 0 (ALIVE); implements only verified `uart2-bus`: `gpq0-3`, `gpq0-4`, function=2, pud=0, `gpq0` CON/PUD 4-bit fields; invalid/extra states rejected | Other banks/states, UART pin electrical settings, UART2 pinmux on physical hardware, regulators and board pin usage remain UNKNOWN |
| UART / debug | ADAPTABLE | `CONFIG_DEBUG_UART_S5P`, base `0x13820000`, declared clock `26000000`; M30 patch adds DM `samsung,exynos-uart` binding; `uart2-bus` pinmux applied only for the verified group; early console possible if S-Boot leaves UART usable | `UART2_PCLK`, `UART2_EXT_UCLK`, `CLKCMU_PERI_UART_2` mux/divider, actual source rate, runtime clock gate, baud, physical access UNKNOWN; no console or Fastboot claim |
| DRAM / memory | ADAPTABLE | Generic previous-stage FDT bank parsing; two source-level banks from exact-model DTS; LMB-based fastboot and payload staging (no hard-coded payload address) | Runtime bank map after S-Boot, reservations, relocation window and payload overlap UNKNOWN; no DDR training invented |
| GIC / timer | REUSABLE (binding only) | GICv2 node with vendor compatibles/registers; ARM generic timer node with PPIs and declared frequency; `CONFIG_ARMV8_CNTFRQ_BROKEN` | GIC security state, PPIs at runtime and `CNTFRQ_EL0` UNKNOWN; U-Boot does not take over the GIC |
| PSCI | UNKNOWN | Vendor `method = "smc"` recorded in evidence | Vendor node uses bare `arm,psci`; U-Boot sysreset binds `arm,psci-0.2` / `1.0`. Version/features UNKNOWN; no reset assumptions |
| eMMC | ADAPTABLE (partial) | `samsung,exynos-dw-mshc` + `samsung,exynos-dwmmc`; verified `dwmmc0@13500000`, reg/reg-names/interrupt, 8-bit `non-removable`, `broken-cd`, `num-slots`, `fifo-depth`; default `sd0_clk`, `sd0_cmd`, `sd0_rdqs`, `sd0_bus1`, `sd0_bus4`, `sd0_bus8`; verified pin/drive/pull/function; `CONFIG_MMC_DW`, `CONFIG_CMD_MMC`, no flash/write commands; M30 patch reads Samsung four-cell SDR/DDR timing `<div f_drv drv sample>` while preserving legacy two-cell U-Boot input; transcribed `samsung,dw-mshc-{ciu-div,sdr-timing,ddr-timing}`; rejects nonzero `FINE_DRIVE` instead of dropping it | No CMU/`ciu` phandles, clock source/rate, `ciu_gate`, pinctrl verification, verified `vmmc`/`vqmmc` supply references, `fixed_voltage` semantic, FMP/SMU/reset quirks, FMP/SMU reset IDs, HS200/HS400/CMDQ implementation or verified boot media; probe still blocked; no storage writes; HS200/HS400 source flags and `samsung,dw-mshc-hs{200,400}*` properties are evidence only; runtime tuning UNKNOWN |
| USB / Fastboot | ADAPTABLE (compiled only) | DWC3 generic, USB gadget, `USB_FUNCTION_FASTBOOT`, `cmd/fastboot`, safe fastboot buffer via LMB; **no fastboot flash commands enabled** | Vendor wrapper compatible `samsung,exynos-dwusb` is not bound by U-Boot's DWC3 glue; node remains disabled; clocks/resets/pinctrl/power/phy UNKNOWN. Fastboot is NOT functional or verified |
| Payload / HakiOS | REUSABLE + ADAPTABLE | Shared `cmd/hakios`, `board/hakios.env`, EFI/`bootefi`, `pack.py`; M30 glue reserves staging memory through LMB | Shared `cmd/hakios.c` still uses design `PAYLOAD_BASE=0xF0000000`; non-overlap with real firmware, DTB, CP/reserved memory and framebuffer UNKNOWN |
| Image integrity | IMPLEMENTED (host side) | HKUB CRC-32/bounds validation, XNUP header validation, Android/FIT packing via shared `pack.py` | No S-Boot image-format/signature acceptance evidence; no physical image test |

---

## 3. Build

### Dependencies

- Pinned U-Boot `v2026.07`, commit `ece349ade2973e220f524ce59e59711cc919263f` (fetched by `shared/u-boot/apply.sh` into `uboot-m30lte/build/`, never into `shared/`).
- AArch64 GCC (`aarch64-linux-gnu-`), GNU make, `dtc`, Python 3, `sha256sum`, `git`.
- No dependency on the archived `~/Projects/m30lte-ios/` workspace.
- Generated source, objects and binaries stay in ignored `uboot-m30lte/build/`.
- `shared/u-boot/apply.sh` fetches pinned source from `U_BOOT_URL` (default `https://source.denx.de/u-boot/u-boot.git`); set `U_BOOT_URL=https://github.com/u-boot/u-boot.git` if the upstream mirror is unreachable. The pinned commit hash is verified before patches are applied.
- On hosts whose system OpenSSL removed the ENGINE API (e.g. OpenSSL 4), building U-Boot's *unused* host FIT/RSA tools requires `HOSTCFLAGS=-DOPENSSL_ENGINE_STUBS`. This only links upstream stub shims for tools this port does not invoke; it does not change U-Boot runtime code or secure boot.

### Commands

```sh
# Host checks (safe at any time, offline):
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/verify-m30-evidence.py
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/validate-m30-board.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/check-scaffold.py
bash -n uboot-m30lte/scripts/build-m30lte.sh

# Gated AArch64 source-level build:
uboot-m30lte/scripts/build-m30lte.sh
```

The wrapper runs the evidence gate over the defconfig, DTS and board C file, then the structural validator, before cloning/applying and building. A rejected value stops the build before `make`. Outputs:

```text
uboot-m30lte/build/u-boot-m30lte/u-boot.bin
uboot-m30lte/build/release/u-boot-m30lte.bin
uboot-m30lte/build/release/SHA256SUMS
```

A successful build is a **source-level artifact only**. It is not a flashable or bootable M30 image, and no release is created from it.

---

## 4. Tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v
```

Coverage:

- evidence manifest validity, pins, duplicate IDs, classifications, UNKNOWN/INFERRED safety, malformed JSON, missing/empty records;
- prohibited donor values and unregistered/unverified literals (negative tests prove rejection);
- defconfig required/forbidden options and missing board target;
- DTS compatibles, node bindings, donor-token rejection, USB-disabled invariant;
- memory-bank parsing, overlap detection, payload containment and framebuffer overlap (negative layouts rejected);
- HKUB container bounds/CRC, XNUP header and size limits;
- HakiOS environment handoff keys and hard-coded-address rejection;
- pinctrl driver registration, verified `uart2-bus`, source-level register fields, invalid/extra pinmux rejection, pure bitfield preservation;
- PMU `samsung,exynos7885-pmu` + syscon registration, DTS address/binding checks, reset `-EOPNOTSUPP`, no unverified register writes;
- verified `samsung,exynos-uart`, UART pinmux + pinctrl DTS integration, explicit UART clock gap;
- source-level `oscclk`, no invented Exynos7904 CMU register tables;
- build-script syntax and end-to-end validator pass on the real overlay. **65 tests total.**

These are text/structural checks. They cannot establish electrical, firmware or boot behavior.

---

## 5. Validation levels — what is and is not proven

| Level | Current state |
|---|---|
| Source-level implementation | DONE: M30 overlay, DTS, defconfig, board glue, evidence gate, tests |
| Successful compilation | DONE: full pinned U-Boot + M30 overlay AArch64 cross-build; `u-boot.bin` + `exynos7904-m30lte.dtb` produced; `u-boot-m30lte.bin` 551912 bytes; `SHA256SUMS` verified with `sha256sum -c`. SHA-256 `56bcb74693ae6850e3d2a4b17d0645e439379cb9976ebe87e21202025934a4e8`. Real drivers in binary: `m30lte_pinctrl`, `m30lte_pinmux_set_field`, `m30lte_reset`, `m30lte`, `exynos_pmu`, `exynos_dwmmc_drv`; registered bindings include `samsung,exynos7885-pinctrl`, `samsung,exynos7885-pmu`, `samsung,exynos-uart`, `samsung,exynos-dw-mshc`, `samsung,exynos-dwmmc`. Environment-specific: `U_BOOT_URL=https://github.com/u-boot/u-boot.git`, `HOSTCFLAGS=-DOPENSSL_ENGINE_STUBS`. No hardware claim |
| Host-side structural tests | DONE: all tests pass |
| Emulation / QEMU | NOT APPLICABLE: no Exynos7904 machine model; a generic emulation result would not validate M30 |
| Physical hardware verification | NOT DONE and NOT AUTHORIZED: no serial capture, no RAM handoff, no USB enumeration |

Passing the gate, the validator or the compiler is never represented as proof that hardware works.

---

## 6. Hardware blockers and required evidence

1. **S-Boot handoff:** no verified no-write RAM-boot command, image format, signature policy, load/jump address or FDT/initramfs convention for SM-M305F. Required: exact-model bootloader evidence or an authorized read-only observation.
2. **Exynos7904 clock/reset:** partial PMU match + source-level `oscclk`, but no full CMU driver, verified clock tree, register tables, PLL/gate/mux/divider initialization, peripheral clocks or reset lines. Required: verified CMU register tables + reset IDs and a verified initialization sequence.
3. **Pinctrl / regulators:** verified `samsung,exynos7885-pinctrl` + `uart2-bus` pinmux implemented; no other bank/states, pin electrical verification, UART2 clock pins or regulators. Required: complete verified pin maps + power constraints for each peripheral.
4. **UART:** vendor compatible `samsung,exynos-uart` is not bound by U-Boot's S5P serial driver; clock and pins unknown. Required: verified binding and clock source, plus a serial capture.
5. **DRAM:** runtime banks/reservations and conflict with historical ADT unresolved. Required: post-S-Boot memory map from an authorized read-only capture.
6. **eMMC:** verified controller inventory, eMMC pinmux, verified source-level SDR/DDR Samsung timing transcription and U-Boot 4-cell compatibility added; no working clock provider, regulator attachment, FMP/SMU/reset quirks, HS200/HS400/CMDQ runtime support, DMA/SMU/FMP state or verified tuning. Required: verified CMU outputs + `ciu`, clock source/rate, `ciu_gate`, supplies, `vmmc`/`vqmmc`, pin verification and tuning.
7. **USB / Fastboot:** wrapper compatible mismatch, node disabled, PHY variant unknown. Required: verified device-mode compatible, clocks, resets, pinctrl, power and PHY values before enabling.
8. **PSCI/GIC/timer runtime:** firmware version, security state and `CNTFRQ_EL0` unknown. Required: read-only firmware/register observation.
9. **Payload:** `PAYLOAD_BASE`, size and non-overlap with real M30 reservations unverified. Required: complete memory map and an authorized no-write handoff test.

Until each item is evidenced, the corresponding code stays absent or disabled; no donor value is substituted.

---

## 7. Future device validation procedure (not performed)

1. Confirm the exact model, board revision, S-Boot version and recovery path from the device itself.
2. Capture serial output without writing any partition.
3. Establish an authorized no-write RAM handoff; never flash BOOT/USERDATA/SYSTEM/RECOVERY or back up partitions.
4. Compare the observed memory map with `M30_EVIDENCE_MANIFEST.md`; only then promote a value from source-level to hardware-verified.
5. Enable one subsystem at a time, with a serial log and a recovery path, starting with debug UART and memory discovery.
6. Validate `hakios load`, EFI handoff and payload bounds with a known-good loader only after U-Boot is confirmed running.

---

## 8. Attribution

Generic code, drivers, DTS infrastructure and build tooling come from U-Boot `v2026.07` / `ece349ade...` (GPL-2.0). HakiOS command, EFI USB transport and packaging come from HakiOS UEFI commit `93e98ee8...`, pinned in `UPSTREAM.md` and `shared/u-boot/`. M30 evidence is transcribed from the exact-model vendor kernel `akhil1999/android_kernel_samsung_m30lte` commit `095206579f...`. No upstream copyright or licence notice was removed.
