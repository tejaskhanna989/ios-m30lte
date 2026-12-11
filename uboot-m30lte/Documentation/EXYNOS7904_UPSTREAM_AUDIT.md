# Exynos 7904 upstream U-Boot support audit

Scope: audit pinned upstream U-Boot `v2026.07` / `ece349ade2973e220f524ce59e59711cc919263f` and exact-model M30 vendor evidence to decide which subsystems can support a real SM-M305F (`m30lte`) board port. This builds on `BOOT_CHAIN_INVESTIGATION.md`; it does not repeat the S-Boot investigation.

No phone access, flashing, partition access, BOOT backup, tag, release, commit, or push was performed. No existing U-Boot source, script, configuration, shared file, test, or workflow was changed.

Compatibility classifications:

- **REUSABLE** — source evidence supports using the existing implementation with its existing bindings.
- **ADAPTABLE** — relevant implementation exists but needs verified M30-specific changes or bindings.
- **MISSING** — no suitable implementation found in the pinned upstream source.
- **UNKNOWN** — insufficient evidence to classify safely.

Evidence classifications remain source-level or preserved-log only; physical behavior is not claimed.

---

## 1. Executive summary

- Upstream U-Boot has a real generic Exynos mobile framework (`CONFIG_ARCH_EXYNOS`, `CONFIG_TARGET_EXYNOS_MOBILE`) designed for primary bootloaders such as S-Boot/S-LK, but it has **no Exynos7904/S5E7904 or `m30lte` board, defconfig, or DTS**.
- Generic infrastructure is substantial: clock CCF helpers, Exynos78x0 pinctrl, S5P UART, Exynos DWMMC, DWC3 USB gadget, Exynos USB PHY, PSCI, GICv2, ARM generic timer, simple framebuffer, EFI, and HakiOS `cmd/hakios`.
- M30-specific gaps are not cosmetic: the exact-model vendor clock binding is `samsung,exynos7885-clock`, upstream has only Exynos7870/850 clock drivers; vendor PMU is `samsung,exynos7885-pmu`, upstream exynos-pmu binds only Exynos7/Exynos850; vendor USB node is disabled; DRAM bank/reserved-memory data conflicts with historical M30 ADT values; incoming S-Boot state is unmeasured.
- The subsystem most safely reusable today is the **offline evidence and packaging framework**, not a hardware driver. The first implementation unit should be an evidence gate that prevents speculative defconfig/DTS/driver values from entering `uboot-m30lte/`.

---

## 2. Subsystem compatibility matrix

| Subsystem | Upstream implementation | Existing SoCs/boards | Status | M30 source evidence | Dependencies / unresolved questions | Safe test |
|---|---|---|---|---|---|---|
| Clock/reset | `drivers/clk/exynos/clk-exynos7870.c`, `drivers/clk/exynos/clk.c`, `drivers/clk/exynos/Kconfig` | Exynos7870 mobile boards; Exynos850 separate | **ADAPTABLE / MISSING for 7904** | vendor `clock-controller@0x12060000` compatible `samsung,exynos7885-clock`, `#clock-cells = <1>`; oscclk `26000000` is a DTS declaration | Need Exynos7904 CMU bindings, gate/mux/div tables, init order, reset/PMU dependencies; Exynos7870 register offsets must not be copied | Unit-test binding names against evidence; compile only after verified driver tables exist |
| Pin control | `drivers/pinctrl/exynos/pinctrl-exynos78x0.c`, `pinctrl-exynos.c` | `samsung,exynos78x0-pinctrl`, `samsung,exynos7870-pinctrl` | **ADAPTABLE / UNKNOWN** | vendor pinctrl nodes at `0x11CB0000`, `0x148F0000`, `0x13430000`, `0x139B0000`; no verified U-Boot compatible mapping | Need exact Exynos7904 bank layout, pinctrl binding, pin functions for UART/eMMC/USB/display | DTS binding test; no pin values until source-verified |
| UART/debug | `drivers/serial/serial_s5p.c`, `CONFIG_S5P_SERIAL`, `CONFIG_DEBUG_UART_S5P` | Exynos4/5/Exynos mobile generic S5P UART | **ADAPTABLE** | vendor `serial_1@13810000` disabled; `serial_2@13820000` `samsung,uart-logging`, `status="okay"` | Need clock source/rate, pinctrl, board physical access, debug UART selection | Offline driver/build check; later read-only serial capture only if device is present and authorized |
| DRAM/memory | `board/samsung/exynos-mobile/exynos-mobile.c`, `arch/arm/mach-exynos/dmc_common.c`, `dmc_init_ddr3.c`, `CONFIG_SKIP_LOWLEVEL_INIT`, `CONFIG_NR_DRAM_BANKS=3` | Exynos mobile boards with prior-stage DRAM setup; legacy Exynos5 SPL DDR paths | **ADAPTABLE / UNKNOWN** | vendor memory nodes `0x80000000 + 0x3DA00000`, `0xC0000000 + 0x40000000`, plus zero-size high nodes; historical M30 ADT conflicts around `0x3D900000` | Need actual post-S-Boot memory map, bank count, reserved regions, relocation window, `CONFIG_SYS_TEXT_BASE`/load addr; no DDR timings may be invented | Offline FDT bank-parser test; compare parsed banks to evidence manifest |
| USB / DWC3 | `drivers/usb/dwc3/dwc3-generic.c`, `drivers/phy/phy-exynos-usbdrd.c`, `drivers/usb/gadget/f_fastboot.c`, `drivers/fastboot/*` | Exynos7870/850 PHY variants; generic DWC3 gadget | **ADAPTABLE / UNKNOWN** | vendor `usb@13600000` `samsung,exynos-dwusb`, DWC3 child, `status="disabled"`; PHY `0x135D0000`, clocks and PMU phandle in vendor DTS | Need M30 board enablement, clocks/resets/pinctrl/power, PHY variant, gadget config; generic fastboot does not prove M30 works | Host build + DT binding checks; USB device mode only on authorized physical test |
| eMMC/storage | `drivers/mmc/exynos_dw_mmc.c`, `CONFIG_MMC_DW_EXYNOS`, `CONFIG_MMC_DW`, tuning helpers | Exynos4/5/78x0-style DWMMC; exynos-mobile defconfig enables MMC_DW | **ADAPTABLE** | vendor `dwmmc0@13500000`, `samsung,exynos-dw-mshc`, `status="okay"`, HS200/HS400/8-bit properties | Need M30 sdr/ddr timing, SMU/FMP quirks, clock source, pinctrl, regulator, boot media path | Offline DT parse + build; no eMMC access or tuning on device |
| Interrupts | `arch/arm/lib/gic-v2.c`, `arch/arm/lib/gic_64.S`, `arch/arm/include/asm/gic.h` | GICv2-compatible boards incl. `arm,cortex-a15-gic`/`a9-gic` | **REUSABLE for DT parsing / UNKNOWN for runtime** | vendor GICv2 compatibles and four reg tuples match upstream of_match | U-Boot GIC init paths assume secure/EL3 context; incoming EL/secure state from S-Boot is UNKNOWN | Compile and DT of_match test; no IRQ assumption on hardware |
| ARM generic timer | `arch/arm/cpu/armv8/generic_timer.c`, `CONFIG_SYS_ARCH_TIMER`, `CONFIG_COUNTER_FREQUENCY`, `CONFIG_ARMV8_CNTFRQ_BROKEN` | all ARM64/exynos-mobile | **REUSABLE with caveat** | vendor timer `arm,armv8-timer`, PPIs 13/14/11/10, `clock-frequency = <26000000>`; exynos-mobile defconfig uses `CONFIG_COUNTER_FREQUENCY=26000000` and `ARMV8_CNTFRQ_BROKEN=y` | DTS frequency is not a `CNTFRQ_EL0` read; physical timer state UNKNOWN | Offline config check; read-only timer evidence only if available |
| PSCI / CPU state | `drivers/firmware/psci.c`, `drivers/sysreset/sysreset_psci.c`, `arch/arm/lib/psci-dt.c` | `arm,psci-0.2`, `arm,psci-1.0`; SMC/HVC | **ADAPTABLE / UNKNOWN** | vendor DT says `compatible = "arm,psci"`, `method = "smc"`, CPU suspend/off/on function IDs | U-Boot driver binds sysreset for 0.2/1.0, not bare `arm,psci`; PSCI version/features on M30 UNKNOWN; exynos-mobile defconfig disables `CONFIG_PSCI_RESET` | Offline driver build; no reset/CPU-on assumption |

---

## 3. Source paths and relevant symbols

### Clock and reset

- `drivers/clk/exynos/clk-exynos7870.c`
  - `exynos7870_cmu_*_probe`, `SAMSUNG_CLK_OPS(...)`, `U_BOOT_DRIVER(exynos7870_cmu_*)`
  - `exynos7870_cmu_peri_ids`: `samsung,exynos7870-cmu-peri`
  - gate tables include UART, MMC, USB DRD reference clock; all are Exynos7870-specific values.
  - Upstream binding: `dts/upstream/Bindings/clock/samsung,exynos7870-cmu.yaml` — `samsung,exynos7870-cmu-{mif,dispaud,fsys,g3d,isp,mfcmscl,peri}`.
- `drivers/clk/exynos/clk.c`
  - `samsung_cmu_register_one`, `samsung_clk_register_gate`, `samsung_clk_register_mux`, `samsung_clk_register_div`.
- `drivers/clk/exynos/Kconfig` / `Makefile`
  - `CONFIG_CLK_EXYNOS7870`, `CONFIG_CLK_EXYNOS850`; no `CONFIG_CLK_EXYNOS7904`.
- `arch/arm/mach-exynos/clock.c`
  - legacy Exynos4/5 `get_uart_clk`, `set_mmc_clk`, PLL helpers; not Exynos7904.
- `drivers/soc/samsung/exynos-pmu.c`
  - `exynos_pmu_ids` binds `samsung,exynos7-pmu` and `samsung,exynos850-pmu`; vendor M30 has `samsung,exynos7885-pmu`.
- `drivers/sysreset/sysreset_psci.c`
  - `psci_sysreset_request`, `psci_sysreset_ops`, generic PSCI reset path.

### Pin control and UART

- `drivers/pinctrl/exynos/pinctrl-exynos78x0.c`
  - `exynos78x0_pin_banks0..7`, `exynos78x0_pin_ctrl`, `exynos7870_pin_ctrl`
  - `exynos78x0_pinctrl_ids`: `samsung,exynos78x0-pinctrl`, `samsung,exynos7870-pinctrl`
  - `U_BOOT_DRIVER(pinctrl_exynos78x0)`.
- `drivers/pinctrl/exynos/pinctrl-exynos.c`
  - `exynos_pinctrl_probe`, `exynos_pinctrl_set_state`, `exynos_pinctrl_setup_peri`.
- `drivers/serial/serial_s5p.c`
  - `s5p_serial_init`, `s5p_serial_baud`, `s5p_serial_setbrg`, `s5p_serial_probe`, `s5p_serial_of_to_plat`
  - `s5p_serial_ids`: `samsung,exynos4210-uart`
  - `get_uart_clk(plat->port_id)` depends on board/SoC clock implementation.
- `drivers/serial/Kconfig`
  - `CONFIG_S5P_SERIAL` default y for `ARCH_EXYNOS`
  - `CONFIG_DEBUG_UART_S5P` depends on `ARCH_EXYNOS`.

### DRAM and memory layout

- `board/samsung/exynos-mobile/exynos-mobile.c`
  - `exynos_prev_bl_get_bootargs`, `get_prev_bl_fdt_addr`
  - `exynos_parse_dram_banks`, `dram_init`, `dram_init_banksize`, `board_early_init_f`
  - `exynos_mem_map[CONFIG_NR_DRAM_BANKS + 2]`, `mem_map`
  - `board_fdt_blob_setup`, `timer_init`, `exynos_fastboot_setup`
- `arch/arm/mach-exynos/dmc_common.c`
  - `mem_ctrl_init`, `dmc_config_zq`, `dmc_config_mrs`, `dmc_config_prech`
- `arch/arm/mach-exynos/dmc_init_ddr3.c`
  - `ddr3_mem_ctrl_init`, `CFG_SYS_SDRAM_BASE`, extensive DDR3 timing writes
- `configs/exynos-mobile_defconfig`
  - `CONFIG_SKIP_LOWLEVEL_INIT=y`, `CONFIG_NR_DRAM_BANKS=3`, `CONFIG_SYS_LOAD_ADDR=0x80000000`

### USB

- `drivers/phy/phy-exynos-usbdrd.c`
  - `exynos_usbdrd_phy_init`, `exynos7870_usbdrd_utmi_init`, `exynos7870_usbdrd_utmi_exit`, `EXYNOS7870_USBDRD_PHY`, `exynos850_usbdrd_utmi_init`
  - `U_BOOT_DRIVER(exynos_usbdrd_phy)`.
- `drivers/usb/dwc3/dwc3-generic.c`
  - `dwc3_generic_probe`, `dwc3_setup_phy`, `dwc3_init`, reset/clock/phy handling.
- `drivers/usb/gadget/f_fastboot.c`
  - Android fastboot USB function descriptors and `fastboot_bind`.
- `drivers/fastboot/fb_common.c`
  - `fastboot_init`, `fastboot_boot`, `fastboot_buf_addr`, `fastboot_buf_size`.
- `drivers/fastboot/Kconfig`
  - `FASTBOOT`, `USB_FUNCTION_FASTBOOT`, `FASTBOOT_BUF_ADDR`, `FASTBOOT_BUF_SIZE`, `FASTBOOT_FLASH`.
- `configs/exynos-mobile_defconfig`
  - `CONFIG_USB_FUNCTION_FASTBOOT=y`, `CONFIG_FASTBOOT_BUF_ADDR=0xdead0000`, `CONFIG_FASTBOOT_FLASH_MMC_DEV=0`, `CONFIG_PHY_EXYNOS_USBDRD=y`.

### eMMC and storage

- `drivers/mmc/exynos_dw_mmc.c`
  - `exynos_dwmmc_get_sclk`, `exynos_dwmmc_set_sclk`, `exynos_dwmmc_execute_tuning`, `exynos_dwmmc_probe`
  - `DWMCI_QUIRK_DISABLE_SMU`, `DWMCI_QUIRK_DISABLE_FMP`, `sdr_timing`, `ddr_timing`.
- `drivers/mmc/Kconfig`
  - `MMC_DW`, `MMC_DW_EXYNOS` (default y for `ARCH_EXYNOS`).
- `doc/device-tree-bindings/exynos/emmc-reset.txt`
  - `samsung,emmc-reset` binding.
- Vendor M30 source: `dwmmc0@13500000`, `samsung,exynos-dw-mshc`, `status="okay"`, HS200/HS400/8-bit properties.

### Interrupts and timers

- `arch/arm/lib/gic-v2.c`
  - `gic_v2_ids`: `arm,cortex-a15-gic`, `arm,cortex-a9-gic`, `arm,gic-400`, etc.
  - `arm_gic_v2_of_xlate`, `U_BOOT_DRIVER(arm_gic_v2)`.
- `arch/arm/lib/gic_64.S`
  - `gic_init_secure`, `gic_init_secure_percpu`, `gic_kick_secondary_cpus`, `gic_wait_for_interrupt`, with `CONFIG_GICV2`/`CONFIG_GICV3` branches.
- `arch/arm/include/asm/gic.h`
  - `GICD_*`, `GICC_*`, `GICR_*` offsets; register-list source, not M30-specific values.
- `arch/arm/cpu/armv8/generic_timer.c`
  - `get_tbclk`, `timer_read_counter`, `CONFIG_ARMV8_CNTFRQ_BROKEN` handling.
- `board/samsung/exynos-mobile/exynos-mobile.c::timer_init`
  - reads `clock-frequency` from the `arm,armv8-timer` DT node into `gd->arch.timer_rate_hz`.
- `arch/arm/Kconfig`
  - `COUNTER_FREQUENCY`, `GICV2`, `GICV3`, `DRIVER_GICV2`, `SYS_ARCH_TIMER`.
- `arch/arm/cpu/armv8/Kconfig`
  - `ARMV8_CNTFRQ_BROKEN` for platforms where S-Boot does not set `CNTFRQ_EL0`.
- `drivers/firmware/psci.c`
  - `invoke_psci_fn`, `psci_bind`, `psci_0_2_get_version`, compatible strings `arm,psci-0.2` / `arm,psci-1.0`.
- `drivers/sysreset/sysreset_psci.c`
  - `psci_sysreset_request`.
- `arch/arm/lib/psci-dt.c`
  - `fdt_psci`; adds/updates PSCI nodes when U-Boot provides PSCI itself.

---

## 4. Reusable upstream infrastructure

**REUSABLE source-level infrastructure:**

- `CONFIG_ARCH_EXYNOS` and `arch/arm/mach-exynos/*` generic ARM64 Exynos code.
- `CONFIG_TARGET_EXYNOS_MOBILE` and `board/samsung/exynos-mobile/` framework for S-Boot/S-LK handoff, previous-stage FDT parsing, DRAM-bank discovery, environment, fastboot setup, and timer init.
- Driver-model core for clock, pinctrl, serial, MMC, PHY, USB, timer, firmware/PSCI, and sysreset.
- GICv2 DT driver compatible with M30 vendor `arm,cortex-a15-gic` / `arm,cortex-a9-gic`.
- ARM64 generic timer path plus `CONFIG_ARMV8_CNTFRQ_BROKEN`.
- DWC3/gadget/fastboot core and Exynos USB PHY variants for Exynos7870/850.
- Exynos DWMMC core and tuning helpers.
- HakiOS `cmd/hakios`, EFI loader handoff, build/apply/pack scripts under `uboot-m30lte/shared/`.

**Not reusable unchanged for M30:** any Exynos7870/Exynos850 clock table, any jackpotlte DTS, any donor board defconfig, any USB/SD/eMMC pin/timing value, or any historical M30 constant not re-derived from exact-model evidence.

---

## 5. Missing Exynos 7904 and M30-specific work

1. No `CONFIG_TARGET_M30LTE`, `m30lte_defconfig`, board Kconfig/Makefile/C file, or verified board-detection rule.
2. No Exynos7904 clock driver; upstream has no `samsung,exynos7904-cmu-*` or `samsung,exynos7885-clock` U-Boot binding.
3. No verified M30 pinctrl compatible mapping or pin groups for UART/eMMC/USB/display.
4. No verified post-S-Boot DRAM map, bank count, reservation policy, relocation base, or payload window.
5. No M30 U-Boot DTS; upstream has no `exynos7904-m30lte.dts` and no usable exact DTS without source-derived work.
6. No verified PMU/reset integration for `samsung,exynos7885-pmu`.
7. No verified USB gadget enablement: vendor DTS node is disabled; clocks/pinctrl/power settings are unknown.
8. No eMMC tuning values or FMP/SMU quirk decision for M30.
9. No measured `CNTFRQ_EL0`, GIC security state, incoming EL/cache state, or PSCI version.
10. No verified non-write S-Boot route or U-Boot physical entry evidence.

---

## 6. Dependency relationships

```text
S-Boot evidence / no-write route
  -> board identity + rev03 DTS evidence
    -> DRAM bank/reserved map
      -> relocation + load address
        -> clock + pinctrl + PMU
          -> serial debug
            -> eMMC storage
              -> USB gadget / fastboot
                -> display/framebuffer
                  -> HakiOS cmd + EFI + loader.efi
                    -> XNUP payload + reserved payload window
                      -> kernel/ADT/memSize/root
```

No later stage is trustworthy until its earlier evidence exists. Clock tables, pin groups, DRAM values, USB tuning, or fastboot buffer addresses must not be inferred from board names or donor configs.

---

## 7. Recommended first implementation unit

**First target:** an offline **M30 evidence-gate tool** inside `uboot-m30lte/`, not a clock driver, defconfig, DTS, or fastboot enablement.

Suggested location when implemented later:

```text
uboot-m30lte/scripts/verify-m30-evidence.py
uboot-m30lte/tests/test_m30_evidence.py
uboot-m30lte/Documentation/M30_EVIDENCE_MANIFEST.md
```

It should:

- record exact-model vendor source revision `095206579f69121278ed1dd5fd0d7975c0705c6a`;
- record pinned U-Boot revision `ece349ade2973e220f524ce59e59711cc919263f`;
- assert which M30 constants are source-corroborated and which are UNKNOWN;
- assert that no `m30lte_defconfig`, DTS, or driver contains invented values;
- fail if future board code cites donor SoC values without an evidence entry;
- run from the host with no phone, no flashing, no partition access, and no network requirement beyond already-vendored evidence.

Why first:

- It has fully understood dependencies: source files and manifest entries only.
- It avoids speculative register values and cannot falsely claim hardware support.
- It is testable entirely offline and fits the existing fail-closed scaffold.
- It prevents premature clock/DTS/defconfig work from becoming the de facto M30 truth.
- It establishes the review gate required before any later subsystem implementation.

This is intentionally a small engineering unit, not documentation-only: it produces executable checks and a machine-readable evidence contract.

---

## 8. Validation strategy

Host-only, immediately possible:

```sh
bash -n uboot-m30lte/scripts/build-m30lte.sh
PYTHONDONTWRITEBYTECODE=1 python3 uboot-m30lte/scripts/check-scaffold.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s uboot-m30lte/tests -v
```

After the evidence gate exists:

1. `verify-m30-evidence.py` passes with only evidenced data.
2. Negative tests inject a donor value and confirm the gate fails.
3. `kernel/assemble`-style pinned-source acquisition is checked by hash, not by trusting a branch name.
4. U-Boot host/DDT binding tests parse only M30-evidenced DTS properties.
5. AArch64 cross-build is allowed only after `m30lte_defconfig` values are evidenced.
6. Android/FIT/QCDT image structure and checksum checks run offline.
7. Physical validation, if ever authorized, begins with read-only serial/USB observation and an explicitly authorized no-write RAM handoff. No flashing, partition writes, BOOT backup, or secure-boot bypass.

---

## 9. Open hardware questions

- Which exact S-Boot image format and no-write RAM boot command, if any, exists on SM-M305F?
- Is `0x80080000` a repeatable U-Boot entry address or only a historical shim case?
- What memory/DTB/initramfs data does S-Boot pass to the next stage?
- What is incoming exception level, security state, MMU/cache state, and register convention?
- What are the final DRAM banks and reserved ranges after S-Boot?
- Is Exynos7904 clock wiring compatible with any Exynos7870/78x0 upstream tables?
- Which UART is physically available and what clock/pin/baud setup is required?
- Does the M30 board enable DWC3 device mode and USB PHY in a way U-Boot can drive?
- What eMMC timing/quirks are needed for the M30 controller and installed storage?
- What GIC security/group setup and timer `CNTFRQ_EL0` state does S-Boot leave?
- Does M30 PSCI match `arm,psci-0.2`/`1.0`, and does it support reset/CPU_ON/AFFINITY_INFO?
- Can the HakiOS payload window be reserved without overlapping firmware, DTB, U-Boot, FB, modem, or trust regions?

No answer should be assumed. Any later implementation must cite exact-model evidence and pass the evidence gate.
