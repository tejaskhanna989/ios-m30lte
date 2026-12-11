#!/usr/bin/env python3
"""Negative and positive tests for the host-only M30 evidence gate.

No phone, flashing, partition access, or network is used. All manifests and
candidate files are synthetic and live in temporary directories.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = ROOT / "uboot-m30lte/scripts/verify-m30-evidence.py"
REAL_MANIFEST = ROOT / "uboot-m30lte/Documentation/M30_EVIDENCE_MANIFEST.md"

BEGIN = "<!-- EVIDENCE_DATA_BEGIN -->"
END = "<!-- EVIDENCE_DATA_END -->"

EXPECTED_PINS = {
    "u_boot": "ece349ade2973e220f524ce59e59711cc919263f",
    "vendor": "095206579f69121278ed1dd5fd0d7975c0705c6a",
    "hakios_uefi": "93e98ee8f8b9ca42f43dbbfd91b10566ba8d328c",
}


def record(rid="TEST_RECORD", **overrides):
    data = {
        "id": rid,
        "description": "Synthetic evidence record for verifier tests.",
        "classification": "VERIFIED",
        "source_ref": "synthetic test source",
        "value": "test-value",
        "safe_for_implementation": True,
        "implementation_tokens": ["test-value"],
        "verification_requirements": "none (synthetic)",
        "physically_measured": False,
    }
    data.update(overrides)
    return data


def base_manifest():
    return {
        "schema_version": 1,
        "pins": dict(EXPECTED_PINS),
        "prohibited": [
            {
                "id": "PROHIBIT_TEST_DONOR_CONFIG",
                "token": "CONFIG_CLK_EXYNOS7870=y",
                "reason": "Synthetic donor-board configuration for tests.",
            }
        ],
        "evidence": [record()],
    }


def write_manifest(folder, data=None, raw=None, name="MANIFEST.md"):
    path = Path(folder) / name
    if raw is None:
        raw = json.dumps(data, indent=2)
    path.write_text(f"{BEGIN}\n```json\n{raw}\n```\n{END}\n", encoding="utf-8")
    return path


def run(*args):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(VERIFIER), *[str(a) for a in args]],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


class EvidenceGateTest(unittest.TestCase):
    def assert_rejected(self, result, needle):
        self.assertNotEqual(
            result.returncode, 0, f"expected rejection; stdout={result.stdout!r} stderr={result.stderr!r}"
        )
        self.assertIn(needle, result.stderr, result.stderr)

    def test_valid_manifest_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = write_manifest(folder, base_manifest())
            result = run("--manifest", manifest)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PASS", result.stdout)

    def test_real_repository_manifest_passes(self):
        result = run("--manifest", REAL_MANIFEST)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS", result.stdout)

    def test_missing_and_wrong_revision_pins_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            del data["pins"]["vendor"]
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "missing revision pin 'vendor'")

            data = base_manifest()
            data["pins"]["u_boot"] = "deadbeef"
            manifest = write_manifest(folder, data, name="WRONG_PIN.md")
            self.assert_rejected(run("--manifest", manifest), "revision pin 'u_boot'")

    def test_duplicate_evidence_ids_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"].append(record())
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "duplicate evidence id 'TEST_RECORD'")

    def test_invalid_classification_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0]["classification"] = "PROVEN"
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "invalid classification")

    def test_unknown_marked_safe_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0].update(
                classification="UNKNOWN", value=None, safe_for_implementation=True, implementation_tokens=[]
            )
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "UNKNOWN record cannot be marked safe")

    def test_unknown_concrete_value_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0].update(
                classification="UNKNOWN", value="0x1234", safe_for_implementation=False, implementation_tokens=[]
            )
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "UNKNOWN record has concrete value")

    def test_inferred_concrete_value_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0].update(
                classification="INFERRED", value="0x13820000", safe_for_implementation=False, implementation_tokens=[]
            )
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "INFERRED value")

    def test_registered_prohibited_donor_configuration_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = write_manifest(folder, base_manifest())
            candidate = Path(folder) / "candidate_defconfig"
            candidate.write_text("CONFIG_CLK_EXYNOS7870=y\n", encoding="utf-8")
            result = run("--manifest", manifest, "--scan", candidate)
            self.assert_rejected(result, "prohibited donor value")

    def test_unregistered_unverified_value_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = write_manifest(folder, base_manifest())
            candidate = Path(folder) / "candidate.dts"
            candidate.write_text("reg = <0x13500000 0x2000>;\n", encoding="utf-8")
            result = run("--manifest", manifest, "--scan", candidate)
            self.assert_rejected(result, "unregistered value")

    def test_evidenced_literal_scan_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0].update(
                value="test register window", safe_for_implementation=True,
                implementation_tokens=["0x80000000", "0x1000"],
            )
            manifest = write_manifest(folder, data)
            candidate = Path(folder) / "candidate.dts"
            candidate.write_text("reg = <0x80000000 0x1000>;\n", encoding="utf-8")
            result = run("--manifest", manifest, "--scan", candidate)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PASS", result.stdout)

    def test_prohibited_value_inside_evidence_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0]["value"] = "CONFIG_CLK_EXYNOS7870=y"
            data["evidence"][0]["implementation_tokens"] = []
            data["evidence"][0]["safe_for_implementation"] = False
            manifest = write_manifest(folder, data)
            self.assert_rejected(run("--manifest", manifest), "registered prohibited donor value")

    def test_malformed_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = write_manifest(folder, raw="{ this is not json")
            self.assert_rejected(run("--manifest", manifest), "malformed evidence JSON")

    def test_missing_markers_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = Path(folder) / "NO_MARKERS.md"
            manifest.write_text("# no evidence block\n", encoding="utf-8")
            self.assert_rejected(run("--manifest", manifest), "expected exactly one")

    def test_empty_and_missing_evidence_records_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"] = []
            self.assert_rejected(run("--manifest", write_manifest(folder, data)), "empty")

            del data["evidence"]
            self.assert_rejected(
                run("--manifest", write_manifest(folder, data, name="NO_EVIDENCE.md")),
                "missing 'evidence' records",
            )

    def test_physical_measurement_claim_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            data = base_manifest()
            data["evidence"][0]["physically_measured"] = True
            self.assert_rejected(run("--manifest", write_manifest(folder, data)), "physically_measured")


if __name__ == "__main__":
    unittest.main()
