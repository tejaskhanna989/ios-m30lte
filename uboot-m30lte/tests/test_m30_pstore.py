#!/usr/bin/env python3
"""Host tests for the M30 pstore/ramoops early-boot log writer.

The core writer is compiled with the host C compiler; region constants are
cross-checked against the manifest evidence record and the DTS node.
Device-verified region (TWRP /sys/module/ramoops/parameters):
base 0x92400000, size 0x8000, record 0x4000, dmesg slot at base+0x4000.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UBOOT = ROOT / "uboot-m30lte"
BOARD = UBOOT / "profiles/samsung/m30lte/u-boot/files/board/samsung/m30lte"
DTS = UBOOT / "profiles/samsung/m30lte/u-boot/files/dts/upstream/src/arm64/exynos/exynos7904-m30lte.dts"
MANIFEST = UBOOT / "Documentation/M30_EVIDENCE_MANIFEST.md"
PATCH = UBOOT / "patches/m30lte/0001-m30lte-board.patch"

PSTORE_C = BOARD / "m30lte_pstore.c"
BASE, SIZE, RECORD = 0x92400000, 0x8000, 0x4000


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def evidence() -> dict:
    text = read(MANIFEST)
    raw = text.split("<!-- EVIDENCE_DATA_BEGIN -->", 1)[1].split("<!-- EVIDENCE_DATA_END -->", 1)[0]
    raw = re.search(r"```json\s*\n(.*?)\n\s*```", raw, re.DOTALL).group(1)
    return {r["id"]: r for r in json.loads(raw)["evidence"]}


def compile_harness(cc: str, folder: Path, body: str) -> Path:
    src = folder / "harness.c"
    src.write_text(body, encoding="utf-8")
    out = folder / "harness"
    result = subprocess.run(
        [cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-I", str(BOARD),
         str(src), str(PSTORE_C), "-o", str(out)],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    if result.returncode:
        raise AssertionError("CCERROR " + " | ".join(result.stderr.splitlines()))
    return out


class WriterCoreTest(unittest.TestCase):
    def setUp(self):
        self.cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        if not self.cc:
            self.skipTest("no host C compiler")

    def run_harness(self, body: str) -> str:
        with tempfile.TemporaryDirectory() as folder:
            out = compile_harness(self.cc, Path(folder), body)
            run = subprocess.run([str(out)], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            return run.stdout

    def test_append_restart_persistence_and_header(self):
        out = self.run_harness(r"""
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "m30lte_pstore.h"
static unsigned char slot[8192 + 64];
int main(void) {
    long n1 = m30lte_pstore_append(slot, 8192, "[M30UBOOT] boot1 line\n", 22);
    assert(n1 > 40);
    assert(m30lte_pstore_record_len(slot, 8192) == (unsigned long)n1);
    assert(slot[2] == 2 && memcmp(slot + 3, "Ramoops", 7) == 0);
    assert(load_len(slot) == (unsigned long)n1);
    /* simulate warm reboot: region content persists, second boot appends */
    long n2 = m30lte_pstore_append(slot, 8192, "[M30UBOOT] boot2 line\n", 22);
    assert(n2 > n1);
    assert(m30lte_pstore_record_len(slot, 8192) == (unsigned long)n2);
    assert(memmem(slot, n2, "boot1 line", 10));
    assert(memmem(slot, n2, "boot2 line", 10));
    assert(memmem(slot, n2, "[M30UBOOTLOG fnv=", 17));
    printf("ok %ld %ld\n", n1, n2);
    return 0;
}
""".replace("load_len(slot)", "((unsigned long)slot[0] | ((unsigned long)slot[1] << 8))"))
        self.assertIn("ok ", out)

    def test_corrupt_record_is_overwritten(self):
        self.run_harness(r"""
#include <assert.h>
#include <string.h>
#include "m30lte_pstore.h"
static unsigned char slot[8192];
int main(void) {
    memset(slot, 0xA5, sizeof(slot));
    assert(m30lte_pstore_record_len(slot, sizeof(slot)) == 0);
    long n = m30lte_pstore_append(slot, sizeof(slot), "fresh log\n", 10);
    assert(n > 0);
    assert(memcmp(slot + 3, "Ramoops", 7) == 0);
    slot[5] ^= 0xFF; /* corrupt magic */
    assert(m30lte_pstore_record_len(slot, sizeof(slot)) == 0);
    n = m30lte_pstore_append(slot, sizeof(slot), "second fresh\n", 13);
    assert(n > 0 && memcmp(slot + 10, "second fresh\n", 13) == 0);
    return 0;
}
""")

    def test_bounds_and_canary(self):
        self.run_harness(r"""
#include <assert.h>
#include <string.h>
#include "m30lte_pstore.h"
static unsigned char buf[1024 + 64];
int main(void) {
    unsigned long i;
    memset(buf, 0x5A, sizeof(buf));
    memset(buf, 0, 1024);
    /* oversized text must truncate inside the slot, canary intact */
    static char big[4096];
    memset(big, 'x', sizeof(big));
    long n = m30lte_pstore_append(buf, 1024, big, sizeof(big));
    assert(n > 0 && n <= 1024);
    for (i = 1024; i < sizeof(buf); i++) assert(buf[i] == 0x5A);
    /* full slot: further appends fail cleanly, record stays valid */
    long m = m30lte_pstore_append(buf, 1024, "more\n", 5);
    assert(m == -28 || m > 0);
    if (m > 0) assert(m <= 1024);
    for (i = 1024; i < sizeof(buf); i++) assert(buf[i] == 0x5A);
    /* undersized region rejected */
    assert(m30lte_pstore_append(buf, 16, "x", 1) < 0);
    return 0;
}
""")


class RegionEvidenceTest(unittest.TestCase):
    def test_manifest_record_and_tokens(self):
        rec = evidence()["VENDOR_RAMOOPS_REGION"]
        self.assertEqual(rec["classification"], "VERIFIED")
        self.assertIs(rec["safe_for_implementation"], True)
        for token in ("0x92400000", "0x8000", "0x4000"):
            self.assertIn(token, rec["implementation_tokens"], token)

    def test_c_constants_match_manifest(self):
        source = read(PSTORE_C)
        for token in ("0x92400000", "0x8000", "0x4000", "0x10060000"):
            self.assertIn(token, source, token)
        rec = evidence()["VENDOR_WATCHDOG_BASE"]
        self.assertEqual(rec["classification"], "VERIFIED")
        self.assertIn("0x10060000", rec["implementation_tokens"])

    def test_dts_ramoops_node(self):
        dts = read(DTS)
        self.assertIn("ramoops@92400000", dts)
        self.assertIn('compatible = "ramoops";', dts)
        self.assertIn("reg = <0x0 0x92400000 0x8000>;", dts)
        self.assertIn("record-size = <0x4000>;", dts)
        self.assertIn("no-map;", dts)

    def test_region_non_overlap(self):
        region = (BASE, BASE + SIZE)
        others = {
            "framebuffer": (0xEC000000, 0xEC000000 + 0x1400000),
            "payload window": (0xF0000000, 0xF0000000 + 0x3F00000),
            "kernel load (generous)": (0x80008000, 0x80008000 + 0x200000),
            "sec_avc_log (cmdline)": (0x9240A000, 0x9240A000 + 0x40000),
            "dram bank1": (0x80000000, 0x80000000),  # containment checked below
        }
        self.assertTrue(others["dram bank1"][0] <= region[0] and region[1] <= 0x80000000 + 0x3DA00000)
        for name, (lo, hi) in others.items():
            if hi == lo:
                continue
            self.assertFalse(region[0] < hi and lo < region[1], name)

    def test_board_integration_points(self):
        self.assertIn("m30lte_pstore.o", read(BOARD / "Makefile"))
        patch = read(PATCH)
        self.assertIn("m30lte_pstore_early();", patch)
        self.assertIn("m30lte_pstore_late();", patch)
        self.assertIn("bl\tm30lte_pstore_entry_hook", patch)  # start.S entry marker
        self.assertIn("MPIDR_EL1", read(PSTORE_C))             # primary-CPU guard
        source = read(PSTORE_C)
        self.assertIn("LMB_MEM_ALLOC_ADDR", source)  # region reservation
        self.assertIn("CurrentEL", source)
        self.assertIn("get_prev_bl_fdt_addr", source)


if __name__ == "__main__":
    unittest.main()
