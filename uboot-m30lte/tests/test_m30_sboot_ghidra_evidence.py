import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class GhidraWorkflowContractTest(unittest.TestCase):
    def test_workflow_pinned_and_hash_gated(self):
        repo = ROOT.parent
        t = (repo / '.github/workflows/m30-sboot-ghidra.yml').read_text()
        self.assertIn('GHIDRA_VERSION: "11.2.1"', t)
        self.assertIn('EXPECTED_ZIP_SHA256: "a0da4c8fb3aa926a2f885f80199d66e1c7d6aba3cb41b11275e6e75e1e01bb92"', t)
        self.assertIn('EXPECTED_SBOOT_SHA256: "f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb"', t)
        self.assertIn('AARCH64:LE:64:v8A', t)
        self.assertIn('analyzeHeadless', t)
        self.assertIn('ExportSbootEvidence.java', t)
        self.assertIn('workflow_dispatch', t)
        self.assertNotIn('apt-get install ghidra', t)

    def test_required_docs_exist(self):
        for name in [
            'M30_SBOOT_GHIDRA_ANALYSIS.md',
            'M30_ANDROID_HEADER_PARSER.md',
            'M30_SBOOT_SIGNATURE_CALL_GRAPH.md',
            'M30_SBOOT_KERNEL_HANDOFF.md',
            'M30_SBOOT_ALTERNATE_PAYLOAD_AUDIT.md',
            'M30_NEXT_BOOT_MILESTONE.md',
        ]:
            p = ROOT / 'docs' / name
            self.assertTrue(p.exists(), name)
            txt = p.read_text()
            self.assertIn('Status', txt)

    def test_manifest_unknowns_still_null(self):
        t = (ROOT / 'Documentation/M30_EVIDENCE_MANIFEST.md').read_text()
        for key in ['SBOOT_IMAGE_FORMAT','SBOOT_RAM_BOOT_ROUTE','DRAM_POST_SBOOT_MAP','ENTRY_EL_CACHE_STATE','SECURE_BOOT_POLICY','PAYLOAD_NON_OVERLAP','UBOOT_ENTRY_ADDRESS','CNTFRQ_EL0_RUNTIME','VENDOR_USB_RESETS']:
            self.assertNotRegex(t, rf"\|\s*`{key}`\s*\|\s*VERIFIED\s*\|")
        self.assertIn('Independent S-Boot Re-Verification Note', t)


if __name__ == '__main__':
    unittest.main()
