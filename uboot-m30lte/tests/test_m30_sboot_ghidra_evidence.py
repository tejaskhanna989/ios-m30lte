import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class GhidraWorkflowContractTest(unittest.TestCase):
    def test_workflow_pinned_and_hash_gated(self):
        repo = ROOT.parent
        t = (repo / '.github/workflows/m30-sboot-ghidra.yml').read_text()
        self.assertIn('GHIDRA_VERSION: "11.2.1"', t)
        self.assertIn('EXPECTED_ZIP_SHA256: "a0da4c8fb3aa926a2f885f80199d66e1c7d6aba3cb41b11275e6e75e1e01bb92"', t)
        self.assertIn('EXPECTED_INNER_SHA256: "38726f9b8b4a9aab2f76ce9a01f35f142437e2b3f9db64d575b836a96ce9ed82"', t)
        self.assertIn('EXPECTED_SBOOT_SHA256: "f5b56d12304f00dc1a2679070bdf749dd19b0bea686a465e33bc7af11f2971bb"', t)
        self.assertIn('EXPECTED_SBOOT_SIZE: "1972752"', t)
        self.assertIn('AARCH64:LE:64:v8A', t)
        self.assertIn('analyzeHeadless', t)
        self.assertIn('ExportSbootEvidence.java', t)
        self.assertIn('workflow_dispatch', t)
        self.assertNotIn('apt-get install ghidra', t)

    def test_secure_input_and_skip_behavior(self):
        repo = ROOT.parent
        t = (repo / '.github/workflows/m30-sboot-ghidra.yml').read_text()
        # Preferred secure mechanisms.
        self.assertIn('M30_FIRMWARE_ZIP_URL', t)
        self.assertIn('M30_FIRMWARE_ZIP_AUTH_HEADER', t)
        self.assertIn('M30_FIRMWARE_RELEASE_TOKEN', t)
        self.assertIn('M30_FIRMWARE_RELEASE_REPO', t)
        self.assertIn('M30_FIRMWARE_RELEASE_TAG', t)
        self.assertIn('M30_FIRMWARE_RELEASE_ASSET', t)
        self.assertIn('fetch_verify_sboot.sh', t)
        # A push without a configured source must skip, not fail.
        self.assertIn('analysis_enabled', t)
        self.assertIn('needs.preflight.outputs.analysis_enabled', t)
        self.assertIn('**SKIPPED**', t)
        # No shell tracing that could print secrets.
        self.assertNotIn('set -x', t)
        self.assertNotIn('echo "${{ secrets.', t)
        self.assertIn('persist-credentials: false', t)

    def test_fetch_script_contract(self):
        script = (ROOT / 'scripts/ghidra/fetch_verify_sboot.sh').read_text()
        self.assertIn('EXPECTED_ZIP_SHA256', script)
        self.assertIn('EXPECTED_INNER_SHA256', script)
        self.assertIn('EXPECTED_SBOOT_SHA256', script)
        self.assertIn('EXPECTED_SBOOT_SIZE', script)
        self.assertIn('M30_CI_TEST_MODE', script)
        self.assertIn('URL/credentials withheld', script)
        self.assertIn('release asset download failed (token withheld)', script)
        self.assertIn('shred -u', script)
        self.assertNotIn('set -x', script)

    def test_required_docs_exist(self):
        for name in [
            'M30_SBOOT_GHIDRA_ANALYSIS.md',
            'M30_SBOOT_CI_INPUT.md',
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
