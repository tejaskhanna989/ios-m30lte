#!/usr/bin/env python3
"""Synthetic tests for the offline Samsung signature-segment analyzer.

Fixtures are constructed bytes only -- no stock firmware material is used
or committed. The analyzer must locate segment boundaries, ranges, and
planted digests in synthetic images.
"""
from __future__ import annotations

import hashlib
import importlib.util
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "uboot-m30lte/scripts/analyze-samsung-segment.py"

spec = importlib.util.spec_from_file_location("seg_analyzer", SCRIPT)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

PAGE = 2048


def synthetic_image(segment: bytes) -> bytes:
    kernel = b"K" * 3000
    ramdisk = b"R" * 3000
    dtbh_size = 0x800
    header = struct.pack(
        "<8s10I16s512s32s1024s",
        b"ANDROID!", len(kernel), 0x10008000,
        len(ramdisk), 0x11000000, 0, 0x10F00000, 0x10000100,
        PAGE, dtbh_size, 0,
        b"", b"", b"\0" * 20, b"",
    ) + struct.pack("<IQI", 0, 0, 1632)
    header = header.ljust(1632, b"\0")[:1632]

    def pad(data: bytes) -> bytes:
        return data + b"\0" * (-len(data) % PAGE)

    dtbh = b"DTBH" + b"\0" * (dtbh_size - 4)
    return pad(header) + pad(kernel) + pad(ramdisk) + dtbh + segment + b"SEANDROIDENFORCE"


class SegmentAnalyzerTest(unittest.TestCase):
    def test_locates_segment_and_trailer(self):
        segment = b"SEANDROIDENFORCE" + b"\0" * 16 + bytes(range(256)) * 4
        image = synthetic_image(segment)
        report = mod.analyze(image)
        self.assertEqual(report["segment_len"], len(segment))
        self.assertTrue(report["trailer_at_end"])
        ranges = report["segment_ranges"]
        self.assertTrue(ranges, "expected at least one nonzero range")
        self.assertEqual(ranges[0][0], 0)

    def test_stock_like_segment_without_end_trailer(self):
        # Stock layout: segment = magic + metadata + 256-byte tail, file ends
        # at the tail (no trailing magic). Analyzer must bound it correctly.
        segment = b"SEANDROIDENFORCE" + b"SignerVer02" + b"\0" * 9 + bytes(
            (i * 7) & 0xFF for i in range(0x220 - 36))
        self.assertEqual(len(segment), 0x220)
        kernel = b"K" * 3000
        ramdisk = b"R" * 3000
        dtbh_size = 0x800
        header = struct.pack(
            "<8s10I16s512s32s1024s",
            b"ANDROID!", len(kernel), 0x10008000,
            len(ramdisk), 0x11000000, 0, 0x10F00000, 0x10000100,
            PAGE, dtbh_size, 0,
            b"", b"", b"\0" * 20, b"",
        ).ljust(1632, b"\0")[:1632]

        def pad(data: bytes) -> bytes:
            return data + b"\0" * (-len(data) % PAGE)

        dtbh = b"DTBH" + b"\0" * (dtbh_size - 4)
        image = pad(header) + pad(kernel) + pad(ramdisk) + dtbh + segment
        report = mod.analyze(image)
        self.assertEqual(report["segment_len"], 0x220)
        self.assertFalse(report["trailer_at_end"])

    def test_digest_search_finds_planted_sha256(self):
        # Locate segment first with a placeholder, then plant the digest of
        # the preceding image (computed over the placeholder layout is fine:
        # we search for the digest of the kernel payload instead).
        kernel = b"K" * 3000
        digest = hashlib.sha256(kernel).digest()
        segment = b"SEANDROIDENFORCE" + b"\0" * 32 + digest + b"\0" * 64
        image = synthetic_image(segment)
        report = mod.analyze(image)
        self.assertIn("sha256(kernel_payload)", report["digest_matches"])


class FeasibilityDocTest(unittest.TestCase):
    def test_matrix_and_verdict_present(self):
        doc = (ROOT / "uboot-m30lte/docs/M30_SIGNED_BOOT_FEASIBILITY.md").read_text()
        for label in ("SUPPORTED", "POSSIBLE BUT UNVERIFIED", "UNAVAILABLE"):
            self.assertIn(label, doc, label)
        self.assertIn("Can this M30 legitimately boot our custom U-Boot without replacing",
                      doc)
        flow = (ROOT / "uboot-m30lte/docs/M30_SBOOT_BOOT_FLOW.md").read_text()
        self.assertIn("conditional GO", flow)


if __name__ == "__main__":
    unittest.main()
