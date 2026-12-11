#!/usr/bin/env python3
"""Host-only tests for the M30 U-Boot overlay. No phone or network access."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "uboot-m30lte/scripts"
spec = importlib.util.spec_from_file_location("m30_board", SCRIPTS / "m30_board.py")
m30 = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m30
spec.loader.exec_module(m30)


def env():
    result = dict(os.environ)
    result["PYTHONDONTWRITEBYTECODE"] = "1"
    return result


class DefconfigTest(unittest.TestCase):
    def test_real_defconfig_is_valid(self):
        cfg = m30.parse_defconfig(m30.DEFCONFIG.read_text())
        self.assertEqual(m30.check_defconfig(cfg), [])

    def test_donor_and_flash_configs_are_rejected(self):
        cfg = m30.parse_defconfig(m30.DEFCONFIG.read_text())
        cfg["CONFIG_CLK_EXYNOS7870"] = "y"
        cfg["CONFIG_FASTBOOT_FLASH"] = "y"
        errors = m30.check_defconfig(cfg)
        self.assertTrue(any("CONFIG_CLK_EXYNOS7870" in e for e in errors))
        self.assertTrue(any("CONFIG_FASTBOOT_FLASH" in e for e in errors))

    def test_missing_target_is_rejected(self):
        cfg = m30.parse_defconfig(m30.DEFCONFIG.read_text())
        del cfg["CONFIG_M30LTE_BOARD"]
        errors = m30.check_defconfig(cfg)
        self.assertTrue(any("CONFIG_M30LTE_BOARD" in e for e in errors))


class DtsTest(unittest.TestCase):
    def test_real_dts_is_valid(self):
        text = m30.DTS.read_text()
        info = m30.parse_dts(text)
        self.assertEqual(m30.check_dts(info, text), [])
        self.assertEqual(len(info.memory), 2)

    def test_donor_dts_comment_is_not_code(self):
        text = m30.DTS.read_text() + "\n/* donor exynos7870-a2corelte is documented, not used */\n"
        info = m30.parse_dts(text)
        errors = m30.check_dts(info, text)
        self.assertFalse(any("exynos7870" in e for e in errors))

    def test_donor_dts_code_is_rejected(self):
        text = m30.DTS.read_text().replace(
            '"samsung,exynos7904"', '"samsung,exynos7870"'
        )
        info = m30.parse_dts(text)
        errors = m30.check_dts(info, text)
        self.assertTrue(any("exynos7870" in e for e in errors))

    def test_missing_gic_is_rejected(self):
        text = m30.DTS.read_text().replace("arm,cortex-a15-gic", "arm,gic-not-real")
        info = m30.parse_dts(text)
        errors = m30.check_dts(info, text)
        self.assertTrue(any("GICv2" in e for e in errors))

    def test_usb_node_matches_verified_m30_dwusb(self):
        text = m30.DTS.read_text()
        info = m30.parse_dts(text)
        errors = m30.check_dts(info, text)
        self.assertFalse(any("USB device node" in e for e in errors))


class MemoryTest(unittest.TestCase):
    def test_real_memory_layout_is_consistent(self):
        info = m30.parse_dts(m30.DTS.read_text())
        self.assertEqual(m30.check_memory_layout(info.memory), [])

    def test_overlapping_banks_are_rejected(self):
        banks = ((0x80000000, 0x40000000), (0xB0000000, 0x10000000))
        errors = m30.check_memory_layout(banks)
        self.assertTrue(any("overlap" in e for e in errors))

    def test_payload_outside_banks_is_rejected(self):
        banks = ((0x80000000, 0x10000000),)
        errors = m30.check_memory_layout(banks)
        self.assertTrue(any("not contained" in e for e in errors))

    def test_payload_over_framebuffer_is_rejected(self):
        banks = ((0x80000000, 0x80000000),)
        framebuffer = (0xF1000000, 0x1000000)
        errors = m30.check_memory_layout(
            banks, framebuffer=framebuffer, payload_size=m30.PAYLOAD_MAX
        )
        self.assertTrue(any("framebuffer" in e for e in errors))

    def test_empty_banks_are_rejected(self):
        self.assertTrue(m30.check_memory_layout(()))


class ImageIntegrityTest(unittest.TestCase):
    def make_hkub(self):
        import importlib.util as iu
        spec = iu.spec_from_file_location("pack", ROOT / "uboot-m30lte/shared/u-boot/pack.py")
        pack = iu.module_from_spec(spec)
        sys.modules[spec.name] = pack
        spec.loader.exec_module(pack)
        return pack, pack.hkub([("loader", b"MZtest")])

    def test_valid_hkub_passes(self):
        _pack, container = self.make_hkub()
        self.assertEqual(m30.verify_hkub(container), [])

    def test_hkub_bad_crc_is_rejected(self):
        _pack, container = self.make_hkub()
        _name, offset, size, _crc, _reserved = m30.struct_unpack_entry(container[16:48])
        damaged = bytearray(container)
        damaged[offset] ^= 0xFF  # corrupt bytes covered by the entry CRC
        errors = m30.verify_hkub(bytes(damaged))
        self.assertTrue(any("CRC" in e for e in errors))

    def test_hkub_bad_magic_is_rejected(self):
        _pack, container = self.make_hkub()
        errors = m30.verify_hkub(b"NOPE" + container[4:])
        self.assertTrue(any("magic" in e for e in errors))

    def test_valid_xnup_passes_and_truncated_is_rejected(self):
        import struct
        valid = b"XNUP" + struct.pack("<I", 4) + b"data"
        self.assertEqual(m30.verify_xnup(valid), [])
        self.assertTrue(m30.verify_xnup(b"XNUP" + struct.pack("<I", 999) + b"data"))
        self.assertTrue(m30.verify_xnup(b"XNUP"))


class HakiOsEnvironmentTest(unittest.TestCase):
    def test_real_environment_is_valid(self):
        self.assertEqual(m30.check_hakios_env(m30.HAKIOS_ENV.read_text()), [])

    def test_missing_haki_command_is_rejected(self):
        text = m30.HAKIOS_ENV.read_text().replace("hakios load", "false load", 1)
        errors = m30.check_hakios_env(text)
        self.assertTrue(any("bootcmd" in e for e in errors))

    def test_hardcoded_address_is_rejected(self):
        text = m30.HAKIOS_ENV.read_text() + "\nhakios_sd_addr_r=0x80000000\n"
        errors = m30.check_hakios_env(text)
        self.assertTrue(any("hard-coded" in e for e in errors))


class GateIntegrationTest(unittest.TestCase):
    def test_real_overlay_passes_all_checks(self):
        self.assertEqual(m30.run_all(), [])

    def test_unregistered_text_base_is_rejected_by_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad_defconfig"
            bad.write_text("CONFIG_SYS_TEXT_BASE=0x80000000\n")
            result = m30.evidence_gate(files=(bad,))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unregistered value", result.stderr)

    def test_donor_config_is_rejected_by_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "bad_defconfig"
            bad.write_text("CONFIG_CLK_EXYNOS7870=y\n")
            result = m30.evidence_gate(files=(bad,))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("prohibited donor value", result.stderr)

    def test_build_script_syntax_is_valid(self):
        result = subprocess.run(
            ["bash", "-n", str(ROOT / "uboot-m30lte/scripts/build-m30lte.sh")],
            capture_output=True, text=True, env=env(), timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
