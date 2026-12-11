import hashlib
import http.server
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ghidra" / "fetch_verify_sboot.sh"
ZIP_NAME = "BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5.zip"
INNER_NAME = "BL_M305FDDU8CVK1_CL22392479_QB59594757_REV00_user_low_ship.tar.md5"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def make_fixture(tmp: Path) -> dict:
    """Build a small synthetic tar.md5-in-zip fixture; never real firmware."""
    sboot = tmp / "sboot.bin"
    sboot.write_bytes(b"\x1f\x20\x03\xd5\xc0\x03\x5f\xd6" + b"synthetic-not-firmware" * 64)

    lz4 = tmp / "sboot.bin.lz4"
    subprocess.run(
        ["lz4", "-f", str(sboot), str(lz4)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    tar_path = tmp / "inner.tar"
    with tarfile.open(tar_path, "w") as tf:
        tf.add(lz4, arcname="sboot.bin.lz4")

    inner = tmp / INNER_NAME
    md5 = hashlib.md5(lz4.read_bytes()).hexdigest()
    inner.write_bytes(tar_path.read_bytes() + f"\n{md5}  sboot.bin.lz4\n".encode("ascii"))

    zip_path = tmp / ZIP_NAME
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(inner, arcname=INNER_NAME)

    return {
        "zip": zip_path,
        "inner": inner,
        "sboot": sboot,
        "zip_sha": sha256(zip_path),
        "inner_sha": sha256(inner),
        "sboot_sha": sha256(sboot),
        "sboot_size": sboot.stat().st_size,
    }


class GhidraInputPipelineTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.fixture = make_fixture(self.tmp)
        self.out = self.tmp / "out"
        self.out.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def base_env(self, fixture=None):
        fixture = fixture or self.fixture
        env = os.environ.copy()
        for key in (
            "FIRMWARE_URL",
            "FIRMWARE_AUTH_HEADER",
            "RELEASE_TOKEN",
            "RELEASE_REPO",
            "RELEASE_TAG",
            "RELEASE_ASSET",
            "TEST_INPUT_FILE",
        ):
            env.pop(key, None)
        env.update(
            {
                "EXPECTED_ZIP_SHA256": fixture["zip_sha"],
                "EXPECTED_INNER_SHA256": fixture["inner_sha"],
                "EXPECTED_SBOOT_SHA256": fixture["sboot_sha"],
                "EXPECTED_SBOOT_SIZE": str(fixture["sboot_size"]),
                "M30_CI_TEST_MODE": "1",
            }
        )
        return env

    def run_script(self, mode="test-file", extra=None, timeout=90, fixture=None):
        env = self.base_env(fixture)
        if mode == "test-file":
            env["TEST_INPUT_FILE"] = str((fixture or self.fixture)["zip"])
        env.update(extra or {})
        return subprocess.run(
            ["bash", str(SCRIPT), "--mode", mode, "--out-dir", str(self.out)],
            env=env,
            text=True,
            capture_output=True,
            timeout=timeout,
        )

    def test_successful_synthetic_input(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        sboot = self.out / "sboot.bin"
        self.assertTrue(sboot.is_file())
        self.assertEqual(sha256(sboot), self.fixture["sboot_sha"])
        meta = json.loads((self.out / "firmware_metadata.json").read_text())
        self.assertEqual(meta["schema"], "m30-sboot-input-metadata-v1")
        self.assertEqual(meta["source_kind"], "test-file")
        self.assertEqual(meta["sboot"]["sha256"], self.fixture["sboot_sha"])
        self.assertNotIn("url", meta)
        self.assertNotIn("token", json.dumps(meta).lower())
        self.assertFalse((self.out / "bl.zip").exists())
        self.assertFalse((self.out / "inner.tar.md5").exists())

    def test_missing_input_fails_closed(self):
        result = self.run_script(mode="auto")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no authorized firmware input configured", result.stderr)
        self.assertFalse((self.out / "sboot.bin").exists())

    def test_invalid_zip_hash(self):
        fixture = dict(self.fixture)
        fixture["zip_sha"] = "0" * 64
        result = self.run_script(fixture=fixture)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ZIP SHA-256 mismatch", result.stderr)
        self.assertFalse((self.out / "sboot.bin").exists())

    def test_invalid_inner_hash(self):
        fixture = dict(self.fixture)
        fixture["inner_sha"] = "0" * 64
        result = self.run_script(fixture=fixture)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("inner TAR.MD5 SHA-256 mismatch", result.stderr)
        self.assertFalse((self.out / "sboot.bin").exists())

    def test_invalid_sboot_hash(self):
        fixture = dict(self.fixture)
        fixture["sboot_sha"] = "0" * 64
        result = self.run_script(fixture=fixture)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SBOOT SHA-256 mismatch", result.stderr)
        self.assertFalse((self.out / "sboot.bin").exists())

    def test_incorrect_sboot_size(self):
        fixture = dict(self.fixture)
        fixture["sboot_size"] = fixture["sboot_size"] + 1
        result = self.run_script(fixture=fixture)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SBOOT size mismatch", result.stderr)
        self.assertFalse((self.out / "sboot.bin").exists())

    def test_non_https_url_rejected(self):
        result = self.run_script(
            mode="url",
            extra={"M30_CI_TEST_MODE": "0", "FIRMWARE_URL": "http://example.com/fw.zip"},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must use HTTPS", result.stderr)

    def test_url_download_success_and_secret_redaction(self):
        token = "dummy-super-secret-token"
        tmp = self.tmp

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(tmp), **kwargs)

            def log_message(self, *args, **kwargs):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/{ZIP_NAME}?token={token}"
            result = self.run_script(
                mode="url",
                extra={
                    "M30_CI_TEST_MODE": "1",
                    "FIRMWARE_URL": url,
                    "FIRMWARE_AUTH_HEADER": f"Authorization: Bearer {token}",
                },
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sha256(self.out / "sboot.bin"), self.fixture["sboot_sha"])
        combined = result.stdout + result.stderr
        self.assertNotIn(token, combined)
        self.assertNotIn(url, combined)
        self.assertNotIn("Authorization:", combined)

    def test_release_incomplete_config_fails(self):
        result = self.run_script(mode="auto", extra={"RELEASE_TOKEN": "dummy-token"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("release mode requires RELEASE_REPO", result.stderr)

    def test_release_asset_mock_success(self):
        bindir = self.tmp / "bin"
        bindir.mkdir()
        fake_gh = bindir / "gh"
        fake_gh.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            'dir=""; asset=""\n'
            'while [ "$#" -gt 0 ]; do\n'
            '  case "$1" in\n'
            '    --dir) dir="$2"; shift 2 ;;\n'
            '    --pattern) asset="$2"; shift 2 ;;\n'
            "    *) shift ;;\n"
            "  esac\n"
            "done\n"
            'cp "$FAKE_ASSET_SOURCE" "$dir/$asset"\n',
            encoding="utf-8",
        )
        fake_gh.chmod(0o755)
        env_path = f"{bindir}:{os.environ.get('PATH', '')}"
        token = "dummy-release-token"
        result = self.run_script(
            mode="release",
            extra={
                "PATH": env_path,
                "FAKE_ASSET_SOURCE": str(self.fixture["zip"]),
                "RELEASE_TOKEN": token,
                "RELEASE_REPO": "owner/private-firmware",
                "RELEASE_TAG": "authorized-v1",
                "RELEASE_ASSET": ZIP_NAME,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sha256(self.out / "sboot.bin"), self.fixture["sboot_sha"])
        self.assertNotIn(token, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
