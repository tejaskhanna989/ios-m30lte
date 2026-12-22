#!/usr/bin/env python3
"""v80 regression: diagnostic gates parsed once, early, and cached.

The m30ipc/m30disp gates used to be parsed lazily at sample/send time and
silently stayed off. They are now parsed in sweet_sample_thread (where
m30smpbudget is parsed) into m30_boot_ipc/m30_boot_disp, and the helpers only
read those globals.
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "xnu/patches-minimal/0449-m30-early-diag-gates.patch"


def main():
    t = P.read_text()
    added = "\n".join(line[1:] for line in t.splitlines()
                     if line.startswith("+") and not line.startswith("+++"))

    # both gates parsed, in the sampler-start function, with a value of 0 when absent
    assert 'PE_parse_boot_argn("m30ipc", &on, sizeof(on)) ? on : 0' in added
    assert 'PE_parse_boot_argn("m30disp", &on, sizeof(on)) ? on : 0' in added
    assert "extern int m30_boot_ipc, m30_boot_disp;" in added
    # enabled, independently disabled, and both disabled are all just the parsed int
    assert added.count("int on = 0;") == 1 and added.count("on = 0;") == 2, \
        "each parse starts from 0 so a disabled flag cannot inherit the other"

    # parsed before the sampling loop and announced once
    assert t.index("m30smpbudget") < t.index("m30ipc")
    assert 'printf("M30 DIAG ipc=%d disp=%d budget=%u\\n"' in added
    # no device access or state change
    for bad in ("IOService", "start(", "open(", "write"):
        assert bad not in added, bad

    # the other patches only consume the cached values (no late parsing)
    for f, flag in (("0446-m30-sampler-receive-port-diag.patch", "m30_boot_ipc"),
                    ("0447-m30-ipc-send-receive-trace.patch", "m30_boot_ipc"),
                    ("0448-m30-display-gpu-inventory.patch", "m30_boot_disp")):
        pt = (ROOT / "xnu/patches-minimal" / f).read_text()
        adds = "\n".join(line[1:] for line in pt.splitlines()
                         if line.startswith("+") and not line.startswith("+++"))
        if f.startswith("0446"):
            assert "int m30_boot_ipc = -1;" in adds and "int m30_boot_disp = -1;" in adds
        else:
            assert f"extern int {flag};" in adds, f
        assert "PE_parse_boot_argn" not in adds, f

    print("[PASS] 0449: gates parsed once at sampler start, cached, no late parsing")
    print("ALL M30 V80 EARLY GATE TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
