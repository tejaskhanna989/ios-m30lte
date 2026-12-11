#!/usr/bin/env python3
"""Host-side eMMC DTS/driver tests. No storage, partition or hardware access."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
OVERLAY = UBOOT / "profiles/samsung/m30lte/u-boot/files"
DTS = OVERLAY / "dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
BOARD = OVERLAY / "board/samsung/m30lte"
PINCTRL = BOARD / "m30lte_pinctrl.c"
DEFCONFIG = OVERLAY / "configs/m30lte_defconfig"
PATCH = UBOOT / "patches/m30lte/0001-m30lte-board.patch"
MANIFEST = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def block(text: str, name: str) -> str:
    match = re.search(rf"{re.escape(name)}\s*\{{", text)
    assert match, name
    start = match.end()
    depth = 1
    index = start
    while index < len(text) and depth:
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
        index += 1
    assert depth == 0, name
    return text[start:index - 1]


def evidence() -> dict:
    text = read(MANIFEST)
    raw = text.split("<!-- EVIDENCE_DATA_BEGIN -->", 1)[1].split("<!-- EVIDENCE_DATA_END -->", 1)[0]
    raw = re.search(r"```json\s*\n(.*?)\n\s*```", raw, re.DOTALL).group(1)
    return {record["id"]: record for record in json.loads(raw)["evidence"]}


class M30EmmcTest(unittest.TestCase):
    def test_verified_controller_registration_and_source_level_dts(self):
        text = read(DTS)
        emmc = block(text, "dwmmc0@13500000")
        self.assertIn('"samsung,exynos-dw-mshc"', emmc)
        self.assertIn('"samsung,exynos-dwmmc"', emmc)
        self.assertIn("reg = <0x0 0x13500000 0x2000>", emmc)
        self.assertIn("<0x0 0x13508000 0x200>", emmc)
        self.assertIn('reg-names = "dw_mmc", "cmdq_mem"', emmc)
        self.assertIn("interrupts = <0 146 0>;", emmc)
        self.assertIn('status = "okay";', emmc)
        self.assertIn("num-slots = <1>;", emmc)
        self.assertIn("non-removable;", emmc)
        self.assertIn("broken-cd;", emmc)
        self.assertIn("bus-width = <8>;", emmc)
        self.assertIn("fifo-depth = <0x40>;", emmc)
        self.assertIn("fixed_voltage;", emmc)
        self.assertIn("supports-8bit;", emmc)
        self.assertIn("supports-cmd23;", emmc)
        self.assertIn("supports-highspeed;", emmc)

    def test_controller_configuration_marks_advanced_modes_as_unproven(self):
        emmc = block(read(DTS), "dwmmc0@13500000")
        for verified_source_flag in (
            "supports-hs400-enhanced-strobe;", "mmc-ddr-1_8v;",
            "mmc-hs200-1_8v;", "mmc-hs400-1_8v;", "support-cmdq;",
            "card-init-hwacg-ctrl;", "supports-erase;",
        ):
            self.assertIn(verified_source_flag, emmc)
        docs = read(UBOOT / "Documentation/M30_PORT.md")
        # Source capability flags must not silently become an implementation claim.
        self.assertNotIn("HS400 verified", docs)
        self.assertNotIn("CMDQ implemented", docs)

    def test_verified_pinmux_groups_match_vendor_and_driver(self):
        text = read(DTS)
        pinctrl = block(text, "pinctrl@13430000")
        required = {
            "sd0_clk": ['"gpf0-0"', "samsung,pin-pud = <0>;"],
            "sd0_cmd": ['"gpf0-1"', "samsung,pin-pud = <3>;"],
            "sd0_rdqs": ['"gpf0-2"', "samsung,pin-pud = <1>;"],
            "sd0_bus1": ['"gpf2-0"', "samsung,pin-pud = <3>;"],
            "sd0_bus4": ['"gpf2-1", "gpf2-2", "gpf2-3"', "samsung,pin-pud = <3>;"],
            "sd0_bus8": ['"gpf2-4", "gpf2-5", "gpf2-6", "gpf2-7"', "samsung,pin-pud = <3>;"],
        }
        for name, needles in required.items():
            match = re.search(rf"{name}:\s*[a-z0-9-]+\s*\{{(.*?)\n\s*\}};", pinctrl, re.DOTALL)
            self.assertIsNotNone(match, name)
            group = match.group(1)
            self.assertIn("samsung,pin-function = <2>;", group, name)
            self.assertIn("samsung,pin-drv = <3>;", group, name)
            for needle in needles:
                self.assertIn(needle, group, name)
        emmc = block(text, "dwmmc0@13500000")
        for phandle in ("sd0_clk", "sd0_cmd", "sd0_rdqs", "sd0_bus1", "sd0_bus4", "sd0_bus8"):
            self.assertIn(f"&{phandle}", emmc, phandle)
        source = read(PINCTRL)
        self.assertIn("M30LTE_DRV_OFFSET\t0x0c", source)
        self.assertIn("M30LTE_PUD_OFFSET\t0x08", source)
        self.assertIn("M30LTE_GPF0_OFFSET\t0x000", source)
        self.assertIn("M30LTE_GPF2_OFFSET\t0x020", source)
        self.assertIn("sd0_cmd_pin_number[] = { 1 }", source)
        self.assertIn("sd0_rdqs_pin_number[] = { 2 }", source)

    def test_unsupported_pinmux_states_and_properties_are_rejected(self):
        source = read(PINCTRL)
        self.assertIn("return -EOPNOTSUPP;", source)
        self.assertIn("return -EINVAL;", source)
        for prop in ("samsung,pin-val", "samsung,pin-con-pdn", "samsung,pin-pud-pdn"):
            self.assertIn(prop, source, prop)
        self.assertNotIn("sd0-clk_fast_slew_rate", read(DTS))
        self.assertNotIn("fast-slew-rate-1x", read(DTS))

    def test_verified_samsung_four_cell_timing_transcription_and_compatibility(self):
        emmc = block(read(DTS), "dwmmc0@13500000")
        self.assertIn("samsung,dw-mshc-sdr-timing = <3 0 4 0>;", emmc)
        self.assertIn("samsung,dw-mshc-ddr-timing = <3 0 4 2>;", emmc)
        self.assertIn("samsung,dw-mshc-ciu-div = <3>;", emmc)
        self.assertIn("samsung,dw-mshc-hs200-timing = <3 0 3 0>;", emmc)
        self.assertIn("samsung,dw-mshc-hs400-timing = <1 0 2 0>;", emmc)
        self.assertIn("samsung,dw-mshc-hs400-ulp-timing = <3 0 2 0>;", emmc)

        patch = read(PATCH)
        self.assertIn("m30lte_read_exynos_timing", patch)
        self.assertIn("Samsung order: CIU_CLK_DIVIDER, FINE_DRIVE, DRIVE, SAMPLE", patch)
        self.assertIn("*sample_clk = timing[3];", patch)
        self.assertIn("*drv_clk = timing[2];", patch)
        self.assertIn("FINE_DRIVE is not silently discarded", patch)
        self.assertIn("if (timing[1])", patch)
        self.assertIn("return -EOPNOTSUPP;", patch)
        # Legacy upstream 2-cell form remains accepted.
        self.assertIn("*sample_clk = timing[0];", patch)
        self.assertIn("*drv_clk = timing[1];", patch)
        self.assertIn("DWMCI_SET_DIV_RATIO(div);", patch)

    def test_unsupported_timing_values_are_rejected_not_dropped(self):
        patch = read(PATCH)
        self.assertIn("err == -EOPNOTSUPP ? err : -EINVAL", patch)
        self.assertRegex(patch, r"if \(err == -EOPNOTSUPP\)\s*\n\+?\s*return err;")
        self.assertNotIn("timing[1] = 0", patch)
        self.assertNotIn("memset(timing", patch)

    def test_no_invented_emmc_tuning_clock_rate_or_reset_values(self):
        emmc = block(read(DTS), "dwmmc0@13500000")
        for forbidden in (
            "clock-frequency", "clock-rate", "clocks =", "clock-names",
            "vmmc-supply", "vqmmc-supply", "regulator-min-microvolt",
            "regulator-max-microvolt", "reset", "resets", "reset-names",
        ):
            self.assertNotIn(forbidden, emmc, forbidden)
        for forbidden_config in (
            "CONFIG_FASTBOOT_FLASH=y", "CONFIG_FASTBOOT_FLASH_MMC_DEV=",
            "CONFIG_MMC_WRITE=y", "CONFIG_CMD_MMC_SWRITE=y",
            "CONFIG_CMD_MMC_RPMB=y", "CONFIG_CMD_MMC_SPEED=y",
        ):
            self.assertNotIn(forbidden_config, read(DEFCONFIG), forbidden_config)
        self.assertNotIn("blk_dwrite", read(PINCTRL))
        self.assertNotIn("part_write", read(PINCTRL))

    def test_clocks_and_regulators_are_documented_as_explicit_blockers(self):
        records = evidence()
        for rid in (
            "VENDOR_EMMC_CLOCKS", "VENDOR_CLOCK_CONTROLLER",
            "VENDOR_EMMC_REGULATORS", "VENDOR_EMMC_SDR_DDR_TIMING",
            "VENDOR_EMMC_PINMUX", "VENDOR_EMMC_CONTROLLER_CONFIG",
        ):
            self.assertIn(rid, records, rid)
            self.assertIs(records[rid]["physically_measured"], False)
            self.assertTrue(records[rid]["source_ref"])
            self.assertTrue(records[rid]["verification_requirements"])
        self.assertFalse(records["VENDOR_EMMC_REGULATORS"]["safe_for_implementation"])
        self.assertIn("no controller supply reference", records["VENDOR_EMMC_REGULATORS"]["value"].lower())
        self.assertIn("FINE_DRIVE", records["VENDOR_EMMC_SDR_DDR_TIMING"]["verification_requirements"])

    def test_no_storage_write_or_flashing_enabled(self):
        rendered = "\n".join(read(path) for path in (DEFCONFIG, DTS, PINCTRL)).lower()
        for forbidden in ("blk_dwrite", "part_write", "mkpart", "repartition", "wipefs", "mke2fs"):
            self.assertNotIn(forbidden, rendered, forbidden)
        build = read(UBOOT / "scripts/build-m30lte.sh").lower()
        for forbidden in ("fastboot", "heimdall", "odin4", "mkpart", "repartition", "wipefs", "mke2fs"):
            self.assertNotIn(forbidden, build, forbidden)


if __name__ == "__main__":
    unittest.main()
