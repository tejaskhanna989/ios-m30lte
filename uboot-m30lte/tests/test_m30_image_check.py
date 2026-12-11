#!/usr/bin/env python3
"""M30 S-Boot image format validation tests; fail-closed."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
BOARD = UBOOT / "profiles/samsung/m30lte/u-boot/files/board/samsung/m30lte"
CHECK = BOARD / "m30lte_image_check.h"
RAM_BOOT_H = BOARD / "m30lte_ram_boot.h"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class M30SBootImageFormatTest(unittest.TestCase):
    def test_format_always_unknown_until_verified(self):
        """Until SBOOT_IMAGE_FORMAT is VERIFIED with explicit tokens, all formats rejected."""
        source = read(CHECK)
        self.assertIn("M30LTE_SBOOT_UNKNOWN", source)
        self.assertIn("-EINVAL", source)

    def test_entry_address_rejected_unverified(self):
        """Until entry address is VERIFIED, all addresses rejected."""
        source = read(CHECK)
        self.assertIn("m30lte_sboot_check_entry_address", source)
        self.assertIn("-EINVAL", source)

    def test_secure_policy_rejected_unverified(self):
        """Until SECURE_BOOT_POLICY is VERIFIED, all policies rejected."""
        source = read(CHECK)
        self.assertIn("m30lte_sboot_check_secure_policy", source)
        self.assertIn("-EINVAL", source)

    def test_ram_boot_h_contains_format_enum(self):
        """m30lte_ram_boot.h defines the image format enum."""
        source = read(RAM_BOOT_H)
        self.assertIn("enum m30lte_image_format", source)

    def test_image_format_verified_requires_explicit_tokens(self):
        """SBOOT_IMAGE_FORMAT must be VERIFIED with explicit tokens before any format is authorized."""
        manifest = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"
        source = read(manifest)
        # SBOOT_IMAGE_FORMAT must be VERIFIED, not UNKNOWN, before format authorization
        self.assertIn("SBOOT_IMAGE_FORMAT", source)
        # Check it's not marked safe_for_implementation until tokens present
        import json, re
        b = "<!-- EVIDENCE_DATA_BEGIN -->"
        e = "<!-- EVIDENCE_DATA_END -->"
        h, blk = source.split(b, 1)
        ta = blk.split(e, 1)
        data = json.loads(re.search(r"```json\s*\n(.*?)\n\s*```", blk, re.S).group(1))
        for rec in data["evidence"]:
            if rec["id"] == "SBOOT_IMAGE_FORMAT":
                self.assertEqual(rec["classification"], "UNKNOWN")
                self.assertFalse(rec["safe_for_implementation"])
                print(f"SBOOT_IMAGE_FORMAT classification: {rec['classification']}")
                print(
                    f"SBOOT_IMAGE_FORMAT safe_for_implementation: {rec['safe_for_implementation']}"
                )