#!/usr/bin/env python3
"""Tests for scaffold structure + safety; no build or hardware test is implied."""
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[2]
CHECK = runpy.run_path(str(ROOT / "uboot-m30lte/scripts/check-scaffold.py"))["check"]


class ScaffoldTest(unittest.TestCase):
    def test_complete_fail_closed_scaffold(self):
        CHECK()

    def test_no_verified_hardware_value_invented(self):
        active = [
            ROOT / "uboot-m30lte/profiles/samsung/m30lte/profile.env.template",
            ROOT / "uboot-m30lte/configs/m30lte_defconfig.template",
            ROOT / "uboot-m30lte/board/samsung/m30lte/README.md",
            ROOT / "uboot-m30lte/profiles/samsung/m30lte/u-boot/files/README.md",
        ]
        text = "\n".join(p.read_text() for p in active)
        self.assertNotRegex(text, r"(?m)^\s*CONFIG_[A-Za-z0-9_]+\s*=")
        for invented in [
            "CONFIG_SYS_SDRAM_BASE=0x", "CONFIG_SYS_TEXT_BASE=0x", "CONFIG_SYS_LOAD_ADDR=0x",
            "GICD=0x", "GICC=0x", "CNTFRQ=0x", "fb-base = <0x", "eMMC=0x",
        ]:
            self.assertNotIn(invented, text)

    def test_active_m30_payload_was_not_left_as_placeholder(self):
        payload = ROOT / "arch/arm64/boot/src/payload.c"
        source = payload.read_text()
        self.assertNotIn("PLACEHOLDER - DO NOT WRITE", source)
        self.assertIn("memsize_usable", source)
        self.assertIn("physical_handoff", source)
        self.assertIn("adt_size", source)
        self.assertIn("memsize", source)
        self.assertIn("adt", source)


if __name__ == "__main__":
    unittest.main()
