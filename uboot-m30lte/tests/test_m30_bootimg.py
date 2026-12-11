#!/usr/bin/env python3
"""Host tests for the experimental M30 BOOT-partition image packager.

Synthetic fixtures only; no real firmware, device, or partition access.
The packager must refuse malformed payloads and must label its output as an
unsigned experimental image (S-Boot signature acceptance is unproven).
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
SCRIPT = UBOOT / "scripts/make-m30-bootimg.py"

spec = importlib.util.spec_from_file_location("make_m30_bootimg", SCRIPT)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def uboot_fixture(size: int = 256) -> bytes:
    data = bytearray(size)
    data[0x38:0x3C] = b"ARM\x64"
    return bytes(data)


def dtb_fixture(size: int = 64) -> bytes:
    data = bytearray(size)
    data[0:4] = b"\xd0\x0d\xfe\xed"
    struct.pack_into(">I", data, 4, size)  # FDT totalsize, big-endian
    return bytes(data)


class BuildImageTest(unittest.TestCase):
    def test_header_fields_and_layout(self):
        uboot, dtb = uboot_fixture(), dtb_fixture()
        ramdisk = b"HKUB" + b"\0" * 4092
        image, info = mod.build_image(uboot, dtb, ramdisk)
        self.assertEqual(image[:8], b"ANDROID!")
        fields = struct.unpack_from("<10I", image, 8)
        kernel_size, kernel_addr, ramdisk_size, ramdisk_addr = fields[0], fields[1], fields[2], fields[3]
        self.assertEqual(kernel_addr, 0x80008000)   # DRAM base 0x80000000 + 0x8000
        self.assertEqual(ramdisk_addr, 0x81000000)  # DRAM base + 0x1000000
        self.assertEqual(fields[7], 2048)           # page size
        self.assertEqual(fields[8], 1)              # header version
        self.assertEqual(kernel_size, len(uboot) + len(dtb))
        self.assertEqual(ramdisk_size, len(ramdisk))
        self.assertEqual(struct.unpack_from("<I", image, mod.HEADER_SIZE - 4)[0], mod.HEADER_SIZE)
        # Kernel payload at page 1, DTB appended immediately after U-Boot.
        self.assertEqual(image[2048 + 0x38:2048 + 0x3C], b"ARM\x64")
        dtb_off = info["dtb_offset_in_image"]
        self.assertEqual(image[dtb_off:dtb_off + 4], b"\xd0\x0d\xfe\xed")
        # Ramdisk at its page-aligned offset with HKUB magic.
        self.assertEqual(image[info["ramdisk_offset_in_image"]:][:4], b"HKUB")
        self.assertEqual(len(image) % 2048, 0)
        # id field: SHA-1(kernel || len || ramdisk || len || second || len || dtbo_size)
        sha = hashlib.sha1()
        for part in (uboot + dtb, ramdisk, b""):
            sha.update(part)
            sha.update(struct.pack("<I", len(part)))
        sha.update(struct.pack("<I", 0))
        self.assertEqual(image[576:576 + 20], sha.digest())
        self.assertEqual(mod.verify_image(image, None), [])

    def test_bad_uboot_magic_rejected(self):
        with self.assertRaises(ValueError):
            mod.build_image(b"\0" * 256, dtb_fixture(), b"")

    def test_bad_dtb_magic_rejected(self):
        bad = bytearray(dtb_fixture())
        bad[0:4] = b"NOPE"
        with self.assertRaises(ValueError):
            mod.build_image(uboot_fixture(), bytes(bad), b"")

    def test_truncated_dtb_totalsize_rejected(self):
        bad = bytearray(dtb_fixture())
        struct.pack_into(">I", bad, 4, 4096)  # claims more than delivered
        with self.assertRaises(ValueError):
            mod.build_image(uboot_fixture(), bytes(bad), b"")

    def test_verify_rejects_tampered_magic_and_capacity(self):
        image, _info = mod.build_image(uboot_fixture(), dtb_fixture(), b"HKUB" + b"\0" * 100)
        tampered = bytearray(image)
        tampered[0:8] = b"NOTBOOT!"
        errors = mod.verify_image(bytes(tampered), None)
        self.assertTrue(any("magic" in e for e in errors), errors)
        errors = mod.verify_image(image, boot_partition_size=len(image) - 2048)
        self.assertTrue(any("capacity" in e for e in errors), errors)
        self.assertEqual(mod.verify_image(image, boot_partition_size=len(image)), [])


class CliTest(unittest.TestCase):
    def run_cli(self, folder: Path, *extra: str) -> subprocess.CompletedProcess:
        uboot = folder / "u-boot.bin"
        dtb = folder / "board.dtb"
        uboot.write_bytes(uboot_fixture())
        dtb.write_bytes(dtb_fixture())
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--u-boot", str(uboot), "--dtb", str(dtb),
             "-o", str(folder / "u-boot-m30lte-boot.img"), *extra],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )

    def test_cli_labels_image_unsigned_and_prints_sha256(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_cli(Path(folder))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("NOT flash-ready", result.stdout)
            self.assertIn("capacity: UNKNOWN", result.stdout)
            self.assertRegex(result.stdout, r"SHA256 [0-9a-f]{64}")
            out = Path(folder) / "u-boot-m30lte-boot.img"
            self.assertEqual(
                hashlib.sha256(out.read_bytes()).hexdigest(),
                result.stdout.split("SHA256 ", 1)[1].split()[0],
            )

    def test_cli_capacity_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            result = self.run_cli(Path(folder), "--boot-partition-size", "2048")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("exceeds BOOT partition capacity", result.stderr)


if __name__ == "__main__":
    unittest.main()
