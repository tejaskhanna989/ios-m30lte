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
    assert "extern int m30_boot_disp;" in added
    assert "m30_boot_disp != 1" in added
    assert "PE_parse_boot_argn" not in added, "no late boot-arg parsing"

    # read-only: matching + counting only, no writes/device access
    assert "getMatchingServices" in added
    assert " %s=%u" in added
    for bad in ("->setProperty", "start(", "open(", "mapDeviceMemory",
                "write", "writeBytes", "IOMemoryDescriptor::withAddress"):
        assert bad not in added, bad

    # bounded fixed class list, covering the Metal/WindowServer/IOSurface chain
    for cls in ("IOAccelerator", "IOMobileFramebuffer", "IOSurfaceRoot", "IOGPU"):
        assert f'"{cls}"' in added, cls

    # iterators/dictionaries released, no leak
    assert "it->release();" in added and "match->release();" in added

    # v76: the helper is exposed and no longer called during early matching
    assert "void\nm30_display_inventory(void)\n{" in added
    assert "\nstatic void\nm30_display_inventory" not in added
    assert "m30_display_inventory();" not in added
    # v79: one bounded summary line, not one line per class
    assert 'snprintf(line + n, sizeof(line) - n, "M30 DISP")' in added
    assert "char line[160];" in added and 'IOLog("%s done\\n", line);' in added
    assert added.count('IOLog("M30 DISP') == 0 and added.count("IOLog(") == 1
    assert '"M30 DISP class %s count %u' not in added
    assert "done" in added, "explicit completion marker even with zero counts"
    # the late, once-only call lives in the sampler patch
    sampler = (ROOT / "xnu/patches-minimal/0446-m30-sampler-receive-port-diag.patch").read_text()
    assert "m30_display_inventory();" in sampler
    assert sampler.index("task_unlock(task)") < sampler.index("m30_display_inventory();")

    print("[PASS] 0448: gated, bounded, read-only GPU/display service inventory")
    print("ALL M30 V73 DISPLAY INVENTORY TESTS PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
