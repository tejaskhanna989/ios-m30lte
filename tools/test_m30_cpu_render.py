#!/usr/bin/env python3
"""v83 regression: compile and run the M30 CPU renderer core tests."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ROOT / "xnu/iokit/Kernel/arm/M30CPURenderCore.h"
TEST = ROOT / "tools/m30_cpu_render_test.c"


def main():
    t = HEADER.read_text()
    # The core must stay usable from the kernel and from host C: no IOKit,
    # no allocation, no libc beyond stdint.
    assert "#include <stdint.h>" in t
    includes = [l for l in t.splitlines() if l.startswith("#include")]
    assert includes == ["#include <stdint.h>"], includes
    for bad in ("IOService", "malloc(", "free(", "memcpy(", "printf("):
        assert bad not in t, f"core must not depend on {bad}"
    assert "m30c_blit" in t and "m30c_present" in t and "m30c_checksum" in t

    cc = shutil.which("clang") or shutil.which("cc")
    assert cc, "no C compiler"
    with tempfile.TemporaryDirectory() as td:
        exe = Path(td) / "m30_cpu_render_test"
        subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", str(HEADER.parent), str(TEST), "-o", str(exe)],
                       check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True)
        print(out.stdout.strip())
        assert "ALL M30 CPU RENDER TESTS PASS" in out.stdout
    print("ALL M30 V83 CPU RENDER HARNESS TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
