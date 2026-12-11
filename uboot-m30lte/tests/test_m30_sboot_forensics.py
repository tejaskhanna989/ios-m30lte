import hashlib
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class SBootForensicsDocTest(unittest.TestCase):
    def test_arch_doc_corrects_arm32_claim(self):
        t = (ROOT / 'docs/M30_SBOOT_ARCHITECTURE_VERIFICATION.md').read_text()
        self.assertIn('AArch64', t)
        self.assertIn('ARM32/Thumb-2', t)  # documents the prior claim
        self.assertIn('corrects the earlier mixed ARM32/Thumb-2 classification', t)

    def test_address_doc_rejects_header_offset_claim(self):
        t = (ROOT / 'docs/M30_SBOOT_ADDRESS_AND_HEADER_ANALYSIS.md').read_text()
        self.assertIn('NOT Android boot-image header load-address fields', t)
        self.assertIn('0xedda8', t)
        self.assertIn('0xeddd8', t)
        self.assertIn('remain **UNKNOWN** (value null)', t)

    def test_manifest_keeps_unknowns_null(self):
        t = (ROOT / 'Documentation/M30_EVIDENCE_MANIFEST.md').read_text()
        # the 7 key unknowns must not be promoted to VERIFIED
        for key in ['SBOOT_IMAGE_FORMAT','SBOOT_RAM_BOOT_ROUTE','DRAM_POST_SBOOT_MAP','ENTRY_EL_CACHE_STATE','SECURE_BOOT_POLICY','PAYLOAD_NON_OVERLAP','UBOOT_ENTRY_ADDRESS']:
            # ensure there is no line marking them VERIFIED
            self.assertNotRegex(t, rf"\|\s*`{key}`\s*\|\s*VERIFIED\s*\|")
            self.assertNotIn(f'"id": "{key}",\n      "classification": "VERIFIED"', t)
        # UNKNOWN nulls remain
        self.assertIn('"value": null', t)

    def test_manifest_has_forensic_note(self):
        t = (ROOT / 'Documentation/M30_EVIDENCE_MANIFEST.md').read_text()
        self.assertIn('Independent S-Boot Re-Verification Note', t)
        self.assertIn('AArch64 (A64)', t)
        self.assertIn('ASCII command-line strings', t)


if __name__ == '__main__':
    unittest.main()
