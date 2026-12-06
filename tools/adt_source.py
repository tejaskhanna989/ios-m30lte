#!/usr/bin/env python3
"""Locate sweet_early_adt_readback.h content: prefer tracked patch 9998b, else xnu-test-final/xnu-clean."""
import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read_header():
    candidates = [
        os.path.join(ROOT, "xnu", "patches-ios27-rebased", "9998b-m30-adt-restore.patch"),
        os.path.join(ROOT, "xnu-test-final", "osfmk", "arm64", "sweet_early_adt_readback.h"),
        os.path.join(ROOT, "xnu-clean", "osfmk", "arm64", "sweet_early_adt_readback.h"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return open(p).read()
    raise FileNotFoundError("sweet_early_adt_readback.h / patch 9998b not found")

def embedded_adt():
    h = read_header()
    m = re.search(r"m30_adt_expected\[M30_ADT_EXPECTED_SIZE\]\s*=\s*\{(.*?)\};", h, re.S)
    assert m, "m30_adt_expected not found"
    return bytes(int(v, 16) for v in re.findall(r"0x([0-9a-fA-F]{2})", m.group(1))), h
