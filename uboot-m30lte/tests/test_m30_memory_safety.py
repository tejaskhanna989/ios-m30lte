#!/usr/bin/env python3
"""Host-only memory/image safety tests added by the M30 source audit.

No phone, network or storage access. C helpers are compiled with the host
compiler in a temporary directory; everything else is structural.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
BOARD = UBOOT / "profiles/samsung/m30lte/u-boot/files/board/samsung/m30lte"
DEFCONFIG = UBOOT / "profiles/samsung/m30lte/u-boot/files/configs/m30lte_defconfig"
DTS = UBOOT / "profiles/samsung/m30lte/u-boot/files/dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
MANIFEST = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"

UNKNOWN_IDS = (
    "SBOOT_IMAGE_FORMAT", "SBOOT_RAM_BOOT_ROUTE", "DRAM_POST_SBOOT_MAP",
    "ENTRY_EL_CACHE_STATE", "SECURE_BOOT_POLICY", "PAYLOAD_NON_OVERLAP",
    "UBOOT_ENTRY_ADDRESS", "CNTFRQ_EL0_RUNTIME", "VENDOR_USB_RESETS",
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def evidence() -> dict:
    text = read(MANIFEST)
    raw = text.split("<!-- EVIDENCE_DATA_BEGIN -->", 1)[1].split("<!-- EVIDENCE_DATA_END -->", 1)[0]
    raw = re.search(r"```json\s*\n(.*?)\n\s*```", raw, re.DOTALL).group(1)
    return {record["id"]: record for record in json.loads(raw)["evidence"]}


def compile_and_run(harness: str, sources: list[Path]) -> None:
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        raise unittest.SkipTest("no host C compiler")
    with tempfile.TemporaryDirectory() as folder:
        test_c = Path(folder) / "harness.c"
        test_c.write_text(harness, encoding="utf-8")
        out = Path(folder) / "harness"
        result = subprocess.run(
            [cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(BOARD),
             str(test_c), *[str(s) for s in sources], "-o", str(out)],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        if result.returncode:
            raise AssertionError(f"compile failed:\n{result.stderr}")
        run = subprocess.run([str(out)], capture_output=True, text=True, timeout=30)
        if run.returncode:
            raise AssertionError(f"harness failed:\n{run.stdout}\n{run.stderr}")


class RamRangeSafetyTest(unittest.TestCase):
    def test_alignment_overflow_and_bank_edges(self):
        harness = r"""
#include <assert.h>
#include <stdint.h>
#include "m30lte_ram_boot.h"
int main(void) {
    uint64_t banks[1][2] = { {0x80000000ULL, 0x1000ULL} };
    /* aligned happy path */
    assert(m30lte_ram_range_check(0x80000000ULL, 4, 0x1000) == 0);
    /* unaligned staging address is rejected */
    assert(m30lte_ram_range_check(0x80000001ULL, 4, 0x1000));
    assert(m30lte_ram_range_check(0x80000004ULL, 4, 0x1000));
    /* zero / undersized */
    assert(m30lte_ram_range_check(0x80000000ULL, 0, 0x1000));
    assert(m30lte_ram_range_check(0x80000000ULL, 3, 0x1000));
    /* size past buffer */
    assert(m30lte_ram_range_check(0x80000000ULL, 0x1001ULL, 0x1000));
    /* address+size wrap */
    assert(m30lte_ram_range_check(UINT64_MAX - 7ULL, 8, UINT64_MAX));
    assert(m30lte_ram_range_check(UINT64_MAX - 3ULL, 4, UINT64_MAX));
    /* bank edges: exact fit passes, one past end fails, end itself fails */
    assert(m30lte_ram_banks_check(0x80000000ULL, 0x1000ULL, banks, 1) == 0);
    assert(m30lte_ram_banks_check(0x80000800ULL, 0x800ULL, banks, 1) == 0);
    assert(m30lte_ram_banks_check(0x80000800ULL, 0x801ULL, banks, 1));
    assert(m30lte_ram_banks_check(0x80001000ULL, 4, banks, 1));
    assert(m30lte_ram_banks_check(0x7ffffff8ULL, 8, banks, 1));
    return 0;
}
"""
        compile_and_run(harness, [BOARD / "m30lte_ram_boot.c"])


class PinmuxBitfieldTest(unittest.TestCase):
    def test_width_and_shift_overflow_edges(self):
        harness = r"""
#include <assert.h>
#include <stdint.h>
#include "m30lte_pinmux_bitfields.h"
int main(void) {
    uint32_t reg = 0xA5A5A5A5u;
    assert(m30lte_pinmux_set_field(reg, 3, 0, 0xf) == reg);        /* width 0 */
    assert(m30lte_pinmux_set_field(reg, 3, 32, 0xf) == reg);       /* width 32 */
    assert(m30lte_pinmux_set_field(reg, 0xffffffffu, 4, 0xf) == reg); /* pin*width wrap */
    assert(m30lte_pinmux_set_field(reg, 8, 4, 0xf) == reg);        /* shift+width > 32 */
    assert(m30lte_pinmux_set_field(0, 7, 4, 0xfu) == 0xf0000000u); /* top nibble */
    assert(m30lte_pinmux_set_field(0, 0, 31, 0xffffffffu) == 0x7fffffffu);
    return 0;
}
"""
        compile_and_run(harness, [BOARD / "m30lte_pinmux_bitfields.c"])


class PackToolTest(unittest.TestCase):
    """pack.py must reject truncated/invalid inputs instead of packing them."""

    def fixtures(self, folder: Path) -> dict[str, Path]:
        ub = bytearray(256)
        ub[0x38:0x3C] = b"ARM\x64"
        files = {
            "uboot": folder / "u-boot.bin",
            "loader": folder / "loader.efi",
            "dtb": folder / "board.dtb",
            "payload": folder / "payload.xnup",
        }
        files["uboot"].write_bytes(bytes(ub))
        files["loader"].write_bytes(b"MZ" + b"\0" * 64)
        files["dtb"].write_bytes(b"\xd0\x0d\xfe\xed" + b"\0" * 60)
        files["payload"].write_bytes(b"XNUP" + struct.pack("<I", 4) + b"data")
        return files

    def run_pack(self, files: dict[str, Path], out: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(UBOOT / "shared/u-boot/pack.py"),
             "--u-boot", str(files["uboot"]), "--loader", str(files["loader"]),
             "--dtb", str(files["dtb"]), "--payload", str(files["payload"]),
             "-o", str(out)],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_valid_fixture_packs(self):
        with tempfile.TemporaryDirectory() as folder:
            files = self.fixtures(Path(folder))
            result = self.run_pack(files, Path(folder) / "out.img")
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_truncated_xnup_declared_size_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            files = self.fixtures(Path(folder))
            files["payload"].write_bytes(b"XNUP" + struct.pack("<I", 9999) + b"data")
            result = self.run_pack(files, Path(folder) / "out.img")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("truncated", result.stderr)

    def test_bad_dtb_magic_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            files = self.fixtures(Path(folder))
            files["dtb"].write_bytes(b"NOPE" + b"\0" * 60)
            result = self.run_pack(files, Path(folder) / "out.img")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("FDT magic", result.stderr)

    def test_missing_payload_file_rejected_cleanly(self):
        with tempfile.TemporaryDirectory() as folder:
            files = self.fixtures(Path(folder))
            files["payload"] = Path(folder) / "does-not-exist.xnup"
            result = self.run_pack(files, Path(folder) / "out.img")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing", result.stderr)


class SourceStructureTest(unittest.TestCase):
    def test_pinctrl_pin_matching_requires_bijection(self):
        source = read(BOARD / "m30lte_pinctrl.c")
        self.assertIn("seen != 1", source)
        self.assertIn('dev_read_string_index(config, "samsung,pins", other,', source)

    def test_image_check_enum_defined_once_in_header(self):
        header = read(BOARD / "m30lte_image_check.h")
        source = read(BOARD / "m30lte_image_check.c")
        self.assertEqual(header.count("enum m30lte_sboot_format {"), 1)
        self.assertEqual(source.count("enum m30lte_sboot_format {"), 0)
        self.assertIn('#include "m30lte_image_check.h"', source)

    def test_hakios_known_size_guards(self):
        source = read(UBOOT / "shared/u-boot/files/cmd/hakios.c")
        self.assertIn("h->header_size < sizeof(*h) + h->count * sizeof(*e)", source)
        self.assertIn("entry_end", source)

    def test_usb_nodes_disabled_until_verified_phy(self):
        dts = read(DTS)
        for needle in ('status = "disabled";',):
            self.assertEqual(dts.count(needle), 2, needle)


class ManifestConsistencyTest(unittest.TestCase):
    def test_all_nine_unknowns_stay_null_and_unsafe(self):
        records = evidence()
        for rid in UNKNOWN_IDS:
            self.assertIn(rid, records, rid)
            rec = records[rid]
            self.assertEqual(rec["classification"], "UNKNOWN", rid)
            self.assertIsNone(rec["value"], rid)
            self.assertIs(rec["safe_for_implementation"], False, rid)
            self.assertEqual(rec["implementation_tokens"], [], rid)


class DefconfigSafetyTest(unittest.TestCase):
    def test_no_storage_write_surface(self):
        cfg = read(DEFCONFIG)
        for forbidden in (
            "CONFIG_MMC_WRITE=y", "CONFIG_CMD_MMC_SWRITE=y", "CONFIG_CMD_MMC_RPMB=y",
            "CONFIG_FS_FAT_WRITE=y", "CONFIG_FASTBOOT_FLASH=y",
            "CONFIG_FASTBOOT_FLASH_MMC_DEV=", "CONFIG_FASTBOOT_FLASH_BLOCK=y",
            "CONFIG_FASTBOOT_CMD_OEM_FORMAT=y", "CONFIG_FASTBOOT_CMD_OEM_PARTCONF=y",
            "CONFIG_FASTBOOT_CMD_OEM_BOOTBUS=y", "CONFIG_CMD_BLKMAP=y",
        ):
            self.assertNotIn(forbidden, cfg, forbidden)
        # The placeholder fastboot buffer address must remain zero: the real
        # buffer comes from the generic LMB allocation at runtime.
        self.assertIn("CONFIG_FASTBOOT_BUF_ADDR=0x0", cfg)


class HardwareReadinessDocTest(unittest.TestCase):
    """Regression guard: the pre-audit readiness doc invented tree contents."""

    def test_no_invented_claims_return(self):
        doc = read(UBOOT / "docs/M30_UBOOT_HARDWARE_READINESS.md")
        for invented in (
            "m30lte_lmb_reserve(", "samsung,exynos7885-clock",
            "0xffffff80fa000000", "20+ verified pinmux",
        ):
            self.assertNotIn(invented, doc, invented)
        self.assertIn("must not be", doc)  # keeps the not-hardware-ready framing
        self.assertIn("status = \"disabled\"", doc)  # USB/PHY reality, audit F10


if __name__ == "__main__":
    unittest.main()
