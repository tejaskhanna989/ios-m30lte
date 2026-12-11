# M30LTE U-Boot boot-chain investigation

Scope: determine how Samsung S-Boot could hand off to U-Boot on SM-M305F (`m30lte`) before implementing board code. No phone access, flashing, partition write, BOOT backup, tag, release, commit, or push was performed. All findings are source-level, preserved-log, or upstream-documentation evidence; no physical boot result is claimed.

Classification:

- **VERIFIED** — directly present in pinned source, preserved physical log, or tool documentation inspected here. A source-level fact is not a measurement of the phone.
- **INFERRED** — a plausible engineering conclusion from VERIFIED evidence; not safe as a hardware value or boot claim.
- **UNKNOWN** — not established by available evidence; must not be filled with donor values.

---

## 1. Verified boot-chain findings

### Existing scaffold

- **VERIFIED:** `uboot-m30lte/` is a fail-closed scaffold, not a board port. `scripts/build-m30lte.sh` stops before fetching/building when `profile.env`, `m30lte_defconfig`, or board overlay is absent.
- **VERIFIED:** shared infrastructure is pinned to U-Boot `v2026.07` / `ece349ade2973e220f524ce59e59711cc919263f` and HakiOS UEFI commit `93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c`; attribution is in `uboot-m30lte/UPSTREAM.md` and `NOTICE.md`.
- **VERIFIED:** shared HakiOS code provides `apply.sh`, `build.sh`, `pack.py`, `cmd/hakios`, `CMD_HAKIOS`, `CMD_BOOTEFI`, `EFI_LOADER`, `EFI_HAKIOS_USB_DEVICE`, and a fail-closed GitHub Release workflow. The workflow targets `tejaskhanna989/ios-m30lte` and is gated by `M30_UBOOT_RELEASE_VERIFIED=true`. No workflow run, tag, release, or binary is claimed.

### Preserved M30 physical boot records

- **VERIFIED (preserved log):** on one preserved physical attempt, S-Boot loaded a custom boot image, printed `device_locked : 0`, printed verification failures including `Verify_Signature_With_Signingtype`, `pit_check_signature (BOOT) invalid`, `SEAndroid MAGIC failure`, and `Starting kernel at 0x80080000...`, then reset/recovery was observed.
- **VERIFIED (conflicting preserved observation):** a user screen transcription from the same class of attempt reported XNU text after boot. The two records conflict and are not reconciled here.
- **INFERRED:** S-Boot on M30 can load a custom Android-style boot image into RAM and attempt a jump to the image kernel address under at least some conditions.
- **UNKNOWN:** whether an unsigned/unmodified U-Boot image would be accepted; whether S-Boot accepts a no-write RAM boot; whether execution reliably reaches U-Boot; whether a signature-verified production route exists; whether the conflicting physical observations can be reproduced.

### Host tool capabilities

- **VERIFIED:** locally installed Heimdall documents `detect`, `download-pit`, `print-pit`, `flash`, and `close-pc-screen`; its documented flash operation writes named partitions or repartitions. It contains no documented “boot from RAM” action.
- **VERIFIED:** the host `fastboot` client supports a `boot KERNEL` command, but this proves only client capability, not that M30 S-Boot implements fastboot boot.
- **INFERRED:** Heimdall download mode is a partition-flashing interface, not an established arbitrary-RAM execution interface.
- **UNKNOWN:** any read-only PC protocol that starts code on SM-M305F without flashing.

### Upstream U-Boot Exynos documentation

- **VERIFIED:** pinned U-Boot documentation (`doc/board/samsung/exynos-mobile.rst`) states that Exynos mobile boards are expected to boot with a primary bootloader such as S-BOOT or S-LK handing control to U-Boot.
- **VERIFIED:** the same documentation says U-Boot is packaged as a FIT image and uses board heuristics to select a DTB.
- **VERIFIED:** the Exynos7870-specific guide packs a QCDT DTB and creates an Android boot image; first installation uses Odin/Heimdall flashing, and U-Boot fastboot is described only after U-Boot is already installed.
- **INFERRED:** the generic Exynos-mobile U-Boot infrastructure may be a starting point for M30 because it is explicitly designed for S-Boot/S-LK handoff.
- **UNKNOWN:** that this generic documentation applies to Exynos7904/SM-M305F or to a no-write flow.

---

## 2. S-Boot handoff possibilities and limitations

| Question | Classification | Finding |
|---|---|---|
| Can S-Boot load an externally supplied image into RAM? | VERIFIED for a preserved custom BOOT attempt; UNKNOWN generally | Preserved logs show a loaded boot image and kernel size. The mechanism was partition-based in that attempt. |
| Can S-Boot transfer execution to an arbitrary RAM address? | PARTIALLY VERIFIED / UNKNOWN | A log says `Starting kernel at 0x80080000...`; no evidence supports arbitrary address selection or a documented U-Boot entry protocol. |
| Can S-Boot accept U-Boot through an existing supported boot interface? | UNKNOWN | Upstream Exynos docs expect S-Boot/S-LK handoff generically; no M30-specific U-Boot image acceptance evidence exists. |
| Can S-Boot provide memory/DTB handoff to U-Boot? | UNKNOWN for M30 | Exynos7870 upstream uses QCDT/`SAVE_PREV_BL_FDT_ADDR`; M30 equipment and bootloader behaviour are not verified. |
| Is fastboot available before U-Boot runs? | UNKNOWN | No M30 evidence. Upstream docs describe U-Boot fastboot only after U-Boot is installed. |
| Is a verified non-destructive test route available? | UNKNOWN / none established | Read-only USB detection is harmless but does not execute code. Kexec would require an already-booted custom kernel and is unrelated to S-Boot acceptance. |
| Is BOOT flashing/recovery acceptable? | Not authorized | Current task forbids flashing, BOOT modification, and partition reads/writes. Historical Odin/Heimdall instructions are not authorization. |

**Conclusion:** the intended chain `S-Boot → U-Boot → USB Fastboot → iOS-M30LTE boot image` is INFERRED/UNKNOWN, not VERIFIED. A no-write route must be established from M30-specific bootloader evidence before any hardware-specific U-Boot code is treated as bootable.

---

## 3. M30 hardware facts and evidence

Evidence sources used here are pinned/source-level:

- exact-model vendor kernel `akhil1999/android_kernel_samsung_m30lte` commit `095206579f69121278ed1dd5fd0d7975c0705c6a`;
- `arch/arm64/boot/dts/exynos/exynos7904-m30lte_swa_open_03.dts`;
- `exynos7904-m30lte_common.dtsi`;
- `exynos7885.dtsi`;
- `exynos7884-rmem.dtsi`;
- `display-lcd_m30_common.dtsi`;
- project `m30lte/PROVENANCE.md`, `m30lte/HARDWARE.md`, `docs/BOOT_PROCESS.md`.

These establish source-level facts for the vendor Linux tree, not measurements of the physical board.

| Area | Classification | Finding |
|---|---|---|
| Device/codename | VERIFIED (target/source) | SM-M305F, `m30lte`, Samsung Galaxy M30 LTE. |
| Board revision | VERIFIED (source) / discrepancy | `exynos7904-m30lte_swa_open_03.dts` sets `model_info-hw_rev = <3>` but its model string says “rev02”. The intended “rev03” label is inconsistent with the model text; do not resolve by guessing. |
| SoC identity | VERIFIED (source) / discrepancy | vendor board DTS says `samsung,exynos7904`, `samsung,Universal7904`; `model_info-chip = <7885>`. Exynos7904 and Exynos7885 labels coexist. Do not assume they are the same U-Boot SoC. |
| CPU topology | VERIFIED (vendor source) | `exynos7885.dtsi` declares six `arm,cortex-a53` CPUs and two `arm,cortex-a73` CPUs, all `enable-method = "psci"`. Physical runtime state remains UNKNOWN. |
| PSCI | VERIFIED (vendor source) | `arm,psci`, `method = "smc"`, CPU suspend `0xC4000001`, CPU off `0x84000002`, CPU on `0xC4000003`. Firmware implementation/version on M30 is UNKNOWN. |
| GIC | VERIFIED (vendor source) | `compatible = "arm,cortex-a15-gic", "arm,cortex-a9-gic"`; reg tuples `0x12301000/0x1000`, `0x12302000/0x1000`, `0x12304000/0x2000`, `0x12306000/0x2000`. This source evidence supports GICv2, not GICv3 redistributors. Hardware re-measurement remains UNKNOWN. |
| ARM timer | VERIFIED (vendor source) | `arm,armv8-timer`, PPIs 13/14/11/10, `clock-frequency = <26000000>`, `use-clocksource-only`. Runtime `CNTFRQ_EL0` is UNKNOWN; a DTS declaration is not a register read. |
| DRAM | VERIFIED (vendor source) / conflict | banks `0x80000000 + 0x3DA00000` and `0xC0000000 + 0x40000000`; zero-size high-bank nodes. Historical M30 ADT records conflict around `0x3D900000` vs `0x3DA00000`. U-Boot usable map/reservations UNKNOWN. |
| Reserved memory | VERIFIED (vendor source) | `exynos7884-rmem.dtsi` declares framebuffer handover, DRAM test, modem, CP log, GNSS, security debug, TIMA, seclog, Wi-Fi/BT, audio, and ion regions. Exact U-Boot-safe reservations UNKNOWN. |
| eMMC | VERIFIED (vendor source) | `dwmmc0@13500000`, `samsung,exynos-dw-mshc`, reg `0x13500000/0x2000` + `0x13508000/0x200`, `status="okay"`, HS200/HS400/8-bit properties in board DTS. Driver applicability to U-Boot is INFERRED; runtime tuning UNKNOWN. |
| UART/debug | VERIFIED (vendor source) | `serial_1: uart@13810000` is disabled; `serial_2: uart@13820000` has `samsung,uart-logging` and `status="okay"`. Whether U-Boot can use it, clock/pin setup, and physical serial access are UNKNOWN. |
| USB device controller | VERIFIED (vendor source) / not enabled | `usb@13600000` (`samsung,exynos-dwusb`) and DWC3 node exist in `exynos7885.dtsi` with `status="disabled"`; PHY at `0x135D0000`. M30 board DTS evidence reviewed did not show `&udc` enabled. U-Boot USB gadget/fastboot is UNKNOWN. |
| Framebuffer/display | VERIFIED (vendor source) | `framebuffer@0xEC000000` size `0x1400000`; M30 panel resolution `1080 2340`, timing refresh `60`. Historical M30 logs also report AppleCLCD/FB output, but physical re-verification for U-Boot is UNKNOWN. |
| Touch/PMIC/regulators | INFERRED / UNKNOWN | Vendor DTS includes touch, PMIC, sleep/pinctrl, and regulator material, but no U-Boot driver wiring is established. No pin/clock/regulator value may be copied without validation. |
| Exception level/cache state | UNKNOWN | Preserved notes conflict: EL1/MMU-off comment vs EL1+EL2 shim handling and an MMU-on observation. U-Boot entry state from S-Boot is not measured. |
| Boot address | HISTORICAL / UNKNOWN | `0x10008000` appears in old Android boot-image headers; `0x80080000` appears in preserved S-Boot logs and linked shim evidence. No verified universal load address for U-Boot. |

---

## 4. Existing upstream components that can be reused

Pinned U-Boot tree inspection at `ece349ade2973e220f524ce59e59711cc919263f`:

- **VERIFIED:** `CONFIG_ARCH_EXYNOS` and `arch/arm/mach-exynos/` exist, with ARM64 Exynos7/Exynos9 paths, generic setup, clock, pinctrl, DMC, PMU, and low-level helpers.
- **VERIFIED:** `CONFIG_TARGET_EXYNOS_MOBILE` exists for generic ARMv8 Exynos mobile devices; upstream documentation explicitly expects S-Boot/S-LK handoff.
- **VERIFIED:** `configs/exynos-mobile_defconfig` includes `CONFIG_POSITION_INDEPENDENT`, `CONFIG_OF_UPSTREAM`, `CONFIG_SAVE_PREV_BL_FDT_ADDR`, `CONFIG_SAVE_PREV_BL_INITRAMFS_START_ADDR`, `CONFIG_MMC_DW`, `CONFIG_USB_DWC3_GENERIC`, `CONFIG_PHY_EXYNOS_USBDRD`, `CONFIG_USB_FUNCTION_FASTBOOT`, `CONFIG_VIDEO_SIMPLE`, and EFI-related options.
- **VERIFIED:** reusable drivers include `drivers/clk/exynos/clk-exynos7870.c`, `drivers/pinctrl/exynos/pinctrl-exynos78x0.c`, `drivers/mmc/exynos_dw_mmc.c`, `drivers/phy/phy-exynos-usbdrd.c`, `drivers/soc/samsung/exynos-pmu.c`, and Exynos video/I2C/SPI/ADC/TMU/PMIC drivers.
- **VERIFIED:** upstream DTS includes `exynos7870-*.dts`, `exynos7885-jackpotlte.dts`, and `exynos7885.dtsi`; no `exynos7904`, `s5e7904`, `m30`, or `m30lte` DTS/defconfig exists.
- **VERIFIED:** HakiOS shared code in `uboot-m30lte/shared/` already provides `hakios` commands, pack/build/apply scripts, and EFI loader handoff plumbing.

**INFERRED:** the safest reuse is generic Exynos infrastructure plus HakiOS command/packaging code, with an M30-specific board/DTS/defconfig added from M30 evidence. Exynos7870 board values must not be copied as M30 values.

---

## 5. Missing M30-specific components

1. **Boot-chain proof:** no verified no-write S-Boot route; no verified M30 U-Boot acceptance, load address, image format, DTB handoff, or secure-boot policy.
2. **Board identity/config:** no `m30lte_defconfig`, `CONFIG_TARGET_M30LTE`, board Kconfig/Makefile/C file, or verified board-detection rule.
3. **Exynos7904 clock driver:** upstream has Exynos7870 and Exynos850 clock drivers, not an Exynos7904 clock driver. `clk-exynos78x0` cannot be assumed compatible from the name.
4. **Device tree:** upstream has Exynos7885 jackpotlte, not M30. A new `exynos7904-m30lte` DTS and U-Boot DTSI must be derived from M30 vendor source with only verified bindings.
5. **DRAM/SPL/handoff:** no verified need for SPL or DDR training when S-Boot is primary is established; no U-Boot `CONFIG_SYS_TEXT_BASE`, load address, malloc/base, bank map, or reserve layout is verified.
6. **Serial/debug:** `uart@13820000` is source-visible, but U-Boot clock, pinctrl, baud, and physical console access are unverified.
7. **eMMC:** vendor source establishes controller presence; U-Boot glue, tuning values, FMP/SMU quirks, and boot media path remain unverified.
8. **USB/fastboot:** vendor DTS shows disabled USB device controller and PHY; clock/pinctrl/gadget init and actual fastboot operation are unverified. Do not claim Fastboot works.
9. **Display/framebuffer:** source-level FB geometry exists; U-Boot simple-framebuffer/panel init, reserved memory, and console path are unverified.
10. **PMIC/regulators/PSCI/timer:** source-level nodes exist; U-Boot drivers, init order, and hardware behavior are unverified.
11. **HakiOS payload reservation:** `PAYLOAD_BASE=0xF0000000`, `hakios-payload@f0000000`, and `PAYLOAD_MAX_SIZE=64 MiB` are HakiOS design values, not M30 memory-map facts. Their non-overlap with S-Boot/U-Boot/DTB/reserved memory is unverified.
12. **Validation evidence:** no serial log of U-Boot on M30, no RAM boot acceptance, no no-write test, and no published binary.

---

## 6. Proposed implementation sequence

All steps are planning only; no step should be treated as authorized physical work.

1. **Evidence gate:** obtain M30-specific S-Boot documentation, bootloader logs, or a verified no-write RAM-boot procedure. Record load address, image format, signature policy, DTB/FDT handoff, initramfs handling, and recovery path. If unavailable, stop before board code.
2. **Select U-Boot topology:** begin from `CONFIG_ARCH_EXYNOS` + generic `TARGET_EXYNOS_MOBILE` concepts, but add an M30-specific board target only after board detection is understood. Do not copy Exynos7870 config values.
3. **Source-level board skeleton:** add only non-speculative files under `profiles/samsung/m30lte/`, `configs/`, `board/samsung/m30lte/`, and `patches/m30lte/`: identity, build glue, and evidence citations. Keep `m30lte_defconfig` absent until values are verified.
4. **Device tree work:** derive a minimal M30 DTS from exact-model vendor source. Separate verified bindings from unknowns. Do not invent clocks, pinmux, regulators, DRAM, GIC, timer, USB, FB, or eMMC values.
5. **Driver bring-up order:** serial/debug first, then clock/pinctrl/PMU, then storage/eMMC, then USB gadget/fastboot, then display, then PSCI/timer secondary-CPU work. Driver compatibility must be source-verified, not inferred from SoC names.
6. **HakiOS integration:** after U-Boot itself runs, integrate `cmd/hakios`, EFI, loader.efi, XNUP payload, and memory reservation checks. Verify no overlap with U-Boot, DTB, firmware, and reserved regions.
7. **Offline validation:** pinned source apply, host checks, AArch64 cross-build, image header check, DTB QCDT packing check, checksum verification, and `build-m30lte.sh` producing an artifact.
8. **Read-only/authorized validation only:** USB detection, existing logs, and later an explicitly authorized no-write RAM-boot test with serial capture. No flashing, partition writes, or BOOT backup prerequisite.
9. **Release gate:** only after verified build + checksums + hardware results + separate authorization; workflow remains fail-closed.

---

## 7. Unresolved hardware questions

- Does SM-M305F S-Boot support any RAM-boot command, and is it allowed without flashing?
- What exact image version/header, load address, and signature policy does it enforce?
- Is the `0x80080000` log address a reliable load/jump address for U-Boot, or only a historical shim case?
- Which DTB/FDT format does S-Boot pass to the next stage on M30?
- What are incoming exception level, MMU state, cache state, and register arguments at U-Boot entry?
- What are the exact DRAM banks, usable top, and reserved ranges after S-Boot?
- Which UART is physically available, and what clock/pin/baud configuration is required?
- Which Exynos7904 clock and pinctrl bindings are actually compatible with upstream Exynos78x0 drivers?
- Does the M30 board enable the DWC3 USB device controller and PHY in a way U-Boot gadget can use?
- Can eMMC be initialized from U-Boot without donor tuning values or vendor blob assumptions?
- What framebuffer/panel init is required, and is memory reserved/usable?
- What PSCI implementation is present, and what CPU/timer state does S-Boot leave?
- Can HakiOS `PAYLOAD_BASE` be reserved without overlapping S-Boot/U-Boot/DTB/firmware/reserved regions?

No answer should be guessed. Any implementation value must be tied to exact-model evidence and reviewed before use.
