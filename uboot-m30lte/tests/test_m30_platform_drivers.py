#!/usr/bin/env python3
"""Host tests for M30 Exynos platform component registration and guards.

These tests inspect actual driver/integration source, check evidence records,
and compile a pure bitfield helper. They never touch hardware or claim a
hardware match. Source-level presence is not physical verification.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
OVERLAY = UBOOT / "profiles/samsung/m30lte/u-boot/files"
BOARD = OVERLAY / "board/samsung/m30lte"
DTS = OVERLAY / "dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
DEFCONFIG = OVERLAY / "configs/m30lte_defconfig"
PATCH = UBOOT / "patches/m30lte/0001-m30lte-board.patch"
MANIFEST = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"

PINCTRL = BOARD / "m30lte_pinctrl.c"
RESET = BOARD / "m30lte_reset.c"
BITFIELDS_C = BOARD / "m30lte_pinmux_bitfields.c"
BITFIELDS_H = BOARD / "m30lte_pinmux_bitfields.h"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def evidence_ids() -> dict:
    text = read(MANIFEST)
    block = text.split("<!-- EVIDENCE_DATA_BEGIN -->", 1)[1].split("<!-- EVIDENCE_DATA_END -->", 1)[0]
    raw = re.search(r"```json\s*\n(.*?)\n\s*```", block, re.DOTALL).group(1)
    return {record["id"]: record for record in json.loads(raw)["evidence"]}


class PinctrlDriverTest(unittest.TestCase):
    def test_driver_registered_for_verified_exynos7885_pinctrl(self):
        source = read(PINCTRL)
        self.assertIn("U_BOOT_DRIVER(m30lte_pinctrl)", source)
        self.assertIn('.compatible = "samsung,exynos7885-pinctrl"', source)
        self.assertIn(".id\t\t= UCLASS_PINCTRL", source)
        self.assertIn(".set_state = m30lte_pinctrl_set_state", source)
        self.assertIn(".probe\t\t= m30lte_pinctrl_probe", source)

    def test_only_source_corroborated_uart2_bus_is_implemented(self):
        source = read(PINCTRL)
        for required in (
            '"uart2-bus"', '"gpq0-3"', '"gpq0-4"',
            '"samsung,pin-function"', '"samsung,pin-pud"',
            "M30LTE_UART2_FUNC\t2", "M30LTE_UART2_PUD\t0",
            "M30LTE_UART2_PIN_RX\t3", "M30LTE_UART2_PIN_TX\t4",
            "M30LTE_PIN_FIELD_WIDTH\t4", "M30LTE_GPQ0_OFFSET\t0x0a0",
            "M30LTE_CON_OFFSET\t0x00", "M30LTE_PUD_OFFSET\t0x08",
            "0x11CB0000", "M30LTE_PINCTRL0_BASE",
        ):
            self.assertIn(required, source, required)

    def test_unsupported_states_and_properties_are_rejected(self):
        source = read(PINCTRL)
        self.assertIn("return -EOPNOTSUPP;", source)
        self.assertIn("return -EINVAL;", source)
        for prop in ("samsung,pin-drv", "samsung,pin-val", "samsung,pin-con-pdn", "samsung,pin-pud-pdn"):
            self.assertIn(prop, source, prop)
        self.assertIn("properties validated above", source)

    def test_pure_bitfield_helper_compiles_and_preserves_neighbors(self):
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        if not cc:
            self.skipTest("no host C compiler")
        harness = r"""
#include <assert.h>
#include <stdint.h>
#include "m30lte_pinmux_bitfields.h"
int main(void) {
    uint32_t reg = 0;
    reg = m30lte_pinmux_set_field(reg, 3, 4, 2);
    assert(reg == (2u << 12));
    reg = m30lte_pinmux_set_field(reg, 4, 4, 2);
    assert(reg == ((2u << 12) | (2u << 16)));
    reg = m30lte_pinmux_set_field(reg, 3, 4, 1);
    assert(((reg >> 12) & 0xfu) == 1u);
    assert(((reg >> 16) & 0xfu) == 2u); /* neighbor preserved */
    assert(m30lte_pinmux_set_field(reg, 3, 4, 0xff) == m30lte_pinmux_set_field(reg, 3, 4, 0xf));
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as folder:
            test_c = Path(folder) / "test_bitfields.c"
            test_c.write_text(harness, encoding="utf-8")
            out = Path(folder) / "test_bitfields"
            result = subprocess.run(
                [cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(BOARD), str(test_c), str(BITFIELDS_C), "-o", str(out)],
                capture_output=True, text=True, timeout=60,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run([str(out)], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)


class PmuResetTest(unittest.TestCase):
    def test_verified_pmu_binding_is_added_not_duplicated(self):
        patch = read(PATCH)
        self.assertIn("drivers/soc/samsung/exynos-pmu.c", patch)
        self.assertIn('+\t\t.compatible = "samsung,exynos7885-pmu",', patch)
        self.assertIn('.compatible = "samsung,exynos7-pmu"', patch)
        self.assertNotIn('U_BOOT_DRIVER(m30lte_pmu)', read(BOARD / "m30lte.c") + patch)
        self.assertIn("CONFIG_EXYNOS_PMU=y", read(DEFCONFIG))
        self.assertIn("CONFIG_DM_RESET=y", read(DEFCONFIG))

    def test_pmu_dts_source_level_reg_and_syscon_only(self):
        dts = read(DTS)
        self.assertIn("pmu_system_controller: system-controller@11c80000", dts)
        self.assertIn('compatible = "samsung,exynos7885-pmu", "syscon";', dts)
        self.assertIn("reg = <0x0 0x11C80000 0x10000>;", dts)
        self.assertNotIn("reset-controller", dts)
        self.assertNotIn("power-domains", dts)

    def test_reset_component_rejects_all_operations_without_register_writes(self):
        source = read(RESET)
        self.assertIn("U_BOOT_DRIVER(m30lte_reset)", source)
        self.assertIn(".id\t= UCLASS_RESET", source)
        for op in (".request", ".rst_assert", ".rst_deassert", ".rst_status"):
            self.assertIn(op, source, op)
        self.assertIn("return -EOPNOTSUPP;", source)
        self.assertNotIn(".of_match", source)
        for forbidden in ("writel", "regmap_write", "regmap_update_bits", "readl", "regmap_read"):
            self.assertNotIn(forbidden, source, forbidden)


class UartDependencyTest(unittest.TestCase):
    def test_serial_binding_added_for_verified_vendor_compatible(self):
        patch = read(PATCH)
        self.assertIn("drivers/serial/serial_s5p.c", patch)
        self.assertIn('+\t{ .compatible = "samsung,exynos-uart",\t.data = PORT_S5P },', patch)
        self.assertIn('compatible = "samsung,exynos-uart";', read(DTS))

    def test_uart2_bus_dts_matches_driver_evidence(self):
        dts = read(DTS)
        self.assertIn("pinctrl-names = \"default\";", dts)
        self.assertIn("pinctrl-0 = <&uart2_bus>;", dts)
        self.assertIn("uart2_bus: uart2-bus", dts)
        match = re.search(r"uart2_bus:\s*uart2-bus\s*\{(.*?)\n\s*\};", dts, re.DOTALL)
        self.assertIsNotNone(match)
        uart2 = match.group(1)
        self.assertIn('samsung,pins = "gpq0-4", "gpq0-3";', uart2)
        self.assertIn("samsung,pin-function = <2>;", uart2)
        self.assertIn("samsung,pin-pud = <0>;", uart2)
        self.assertNotIn("samsung,pin-drv", uart2)

    def test_uart_clock_gap_remains_explicit_not_filled_with_donor_values(self):
        source = read(PINCTRL)
        dts = read(DTS)
        cfg = read(DEFCONFIG)
        self.assertNotIn("GATE_UART2", dts)
        self.assertNotIn("UART_2", dts)
        self.assertNotIn("CONFIG_CLK_EXYNOS7870=y", cfg)
        self.assertNotIn("CONFIG_CLK_EXYNOS850=y", cfg)
        self.assertNotIn("CONFIG_PINCTRL_EXYNOS78x0=y", cfg)
        self.assertNotIn("0xdead0000", cfg)
        # M30 already has a source-level debug UART path; full DM clocking is blocked.
        m30lte = read(BOARD / "m30lte.c")
        self.assertIn("CONFIG_DEBUG_UART_CLOCK", m30lte)
        self.assertIn("NOT a measured UART source", m30lte)


class ClockAndDtsValidationTest(unittest.TestCase):
    def test_source_level_oscillator_is_recorded_but_peripheral_clocks_are_not_faked(self):
        dts = read(DTS)
        self.assertIn('compatible = "fixed-clock";', dts)
        self.assertIn("clock-frequency = <26000000>;", dts)
        self.assertIn("oscclk", dts)
        self.assertNotIn("CLKCMU_PERI_UART_2", dts)
        self.assertNotIn("CLK_CON_GAT", dts)
        records = evidence_ids()
        self.assertEqual(records["VENDOR_OSCCLK_26MHZ"]["classification"], "VERIFIED")
        self.assertNotIn("CLK_EXYNOS7904", read(DEFCONFIG))

    def test_pinctrl_and_pmu_literals_are_registered_as_source_level_evidence(self):
        records = evidence_ids()
        for rid in (
            "VENDOR_PMU_CONTROLLER", "VENDOR_PINCTRL_CONTROLLER",
            "VENDOR_UART2_BUS_PINMUX", "VENDOR_UART2_BUS_REGISTER_LAYOUT",
            "VENDOR_OSCCLK_26MHZ",
        ):
            self.assertIn(rid, records, rid)
            self.assertEqual(records[rid]["classification"], "VERIFIED")
            self.assertIs(records[rid]["physically_measured"], False)
            self.assertTrue(records[rid]["source_ref"])
            self.assertTrue(records[rid]["verification_requirements"])

    def test_dtc_structure_when_dtc_is_available(self):
        dtc = shutil.which("dtc")
        if not dtc:
            self.skipTest("dtc not installed")
        result = subprocess.run(
            [dtc, "-O", "dtb", "-o", os.devnull, "-I", "dts", str(DTS)],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        # Warnings are acceptable; hard DTC errors are not. Filter known
        # source-level warnings while failing any "Error"/"FATAL" diagnostic.
        diagnostic = result.stderr.lower()
        self.assertNotIn("fatal", diagnostic, result.stderr)
        self.assertNotRegex(diagnostic, r"\berror\b", result.stderr)


if __name__ == "__main__":
    unittest.main()
