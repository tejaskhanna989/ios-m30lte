#!/usr/bin/env python3
"""v73 regression: read-only display/GPU IOKit inventory (patch 0448)."""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "xnu/patches-minimal/0448-m30-display-gpu-inventory.patch"


def main():
    t = P.read_text()
    added = "\n".join(line[1:] for line in t.splitlines()
                     if line.startswith("+") and not line.startswith("+++"))

    # gated on the M30 board and on a boot arg, default silent
    assert "ARM64_BOARD_CONFIG_M30LTE" in t
    assert 'PE_parse_boot_argn("m30disp", v, sizeof(v))' in added
    assert "v[0] != '1'" in added

    # read-only: matching + counting only, no writes/device access
    assert "getMatchingServices" in added
    assert "count %u" in added
    for bad in ("->setProperty", "start(", "open(", "mapDeviceMemory",
                "write", "writeBytes", "IOMemoryDescriptor::withAddress"):
        assert bad not in added, bad

    # bounded fixed class list, covering the Metal/WindowServer/IOSurface chain
    for cls in ("IOAccelerator", "IOMobileFramebuffer", "IOSurfaceRoot", "IOGPU"):
        assert f'"{cls}"' in added, cls

    # iterators/dictionaries released, no leak
    assert "it->release();" in added and "match->release();" in added

    # runs after matching started, not before
    assert t.index("Failed to start IOService matching") < t.index("m30_display_inventory();")

    print("[PASS] 0448: gated, bounded, read-only GPU/display service inventory")
    print("ALL M30 V73 DISPLAY INVENTORY TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
