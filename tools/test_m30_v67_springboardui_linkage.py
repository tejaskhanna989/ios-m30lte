#!/usr/bin/env python3
"""v67 regression: SpringBoardUI linkage + bitmap fast-path replay fix.

Binary evidence (20H392 dyld cache, extracted locally, not vendored):
- SpringBoarddirectly LC_LOADs SpringBoardUI.framework/SpringBoardUI.
- DSC importers of SpringBoardUI: SpringBoard, ControlCenterUI, CoverSheet,
  SiriUIActivation, SpotlightUI, AXSpringBoardServerInstance, 3x
  ControlCenter bundles, CheckerBoard.app, HomeCaptiveViewService.app.
- +[SpringBoardUI load]: w23 = (NSClassFromString("XCTestConfiguration")==nil);
  if w23 -> NSAssert "This process should not be linking or loading
  SpringBoardUI.framework (rdar://problem/26143166)". SearchUI-loaded path
  clears w23. Retargeting the literal to NSObject makes the probe succeed.

v66 root cause: the retarget (0425/0426) ran on slow/mapped/chunk paths but
NOT on vm_page_validate_cs()'s bitmap fast path. The CS bitmap is per-vnode
(shared): first faulter patches its copy (xctest=1) and sets the bitmap;
SpringBoard's fresh copy then takes the fast path unpatched and aborts.

This test asserts, pre-packaging:
1. Patch 0442 replays the fix-up in vm_page_validate_cs fast path, tainted-skip.
2. No security weakening in 0442/0443.
3. Colliding no-op sweet patches 0118-0120 are absent from the patch set.
4. Patch 0443 STR trailer carries the process name (attribution survives wrap).
5. If the external IPSW cache is present, re-derive the Mach-O evidence
   (SpringBoard LC_LOAD SpringBoardUI; XCTestConfiguration cstring present;
   no UTF-16 form, so ASCII-only probing is sufficient for this bug).
"""
from __future__ import annotations
import shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PM = ROOT / "xnu/patches-minimal"

def main():
    p442 = (PM / "0442-m30-xctest-bitmap-fastpath-replay.patch").read_text()
    p443 = (PM / "0443-m30-str-scan-trailer-attribution.patch").read_text()

    # 1. fast-path replay in vm_page_validate_cs, after the fast check
    assert "vm_page_validate_cs_fast(page, fault_page_size, fault_phys_offset)" in p442
    assert "m30_xctest_probe_fixup((void *)kaddr, mo_offset);" in p442, \
        "0442 must replay the probe fix-up on the bitmap fast path"
    assert "!VMP_CS_TAINTED(page, fault_page_size, fault_phys_offset)" in p442, \
        "tainted/writable-mapped pages must be skipped"
    assert "phystokv" in p442 and "VM_PAGE_GET_PHYS_PAGE(page)" in p442
    # replay must be inside vm_page_validate_cs (before map_and_validate fallback)
    assert p442.index("vm_page_validate_cs_fast") < p442.index("m30_xctest_probe_fixup((void *)kaddr")

    # 2. no security weakening
    for bad in ("cs_enforcement_disable", "amfi_get_out_of_my_way",
                "launchd_unsecure_cache", "CSDebugDisable",
                "vmp_cs_tainted = 0", "cs_validate_page", "cs_validate_range"):
        assert bad not in p442 and bad not in p443, f"forbidden string {bad!r} in v67 patches"
    print("[PASS] 0442: bitmap fast-path replay, tainted-skip, no CS weakening")

    # 3. colliding no-op sweet series removed
    for gone in ("0118-sweet-ui-presentation-fix.patch",
                 "0119-sweet-ui-presentation-enhancement.patch",
                 "0120-sweet-springboardui-fix.patch"):
        assert not (PM / gone).exists(), f"{gone} must be removed (no-op, colliding numbering)"
    print("[PASS] no-op sweet 0118-0120 patches removed")

    # 4. trailer attribution
    assert 'STR done %s:' in p443 and "name" in p443
    print("[PASS] 0443: STR trailer carries dying process name")

    # 5. optional Mach-O evidence from external IPSW (local only, skipped in CI if absent)
    ipsw = Path("/home/tejas/ipsw-work/ipsw")
    repacked = Path("/home/tejas/ipsw-work/repacked.ipsw")
    if not (ipsw.exists() and repacked.exists()):
        print("[SKIP] external IPSW not present; Mach-O linkage evidence not re-derived")
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            for img in ("SpringBoard", "SpringBoardUI"):
                r = subprocess.run([str(ipsw), "dyld", "extract", str(repacked), img,
                                    "--force", "-o", td],
                                   capture_output=True, text=True, timeout=600)
                assert r.returncode == 0, (img, r.stdout[-500:], r.stderr[-500:])
            sb = Path(td) / "SpringBoard"; sbui = Path(td) / "SpringBoardUI"
            assert sb.exists() and sbui.exists()
            loads = subprocess.run(["llvm-objdump", "--macho", "--private-headers", str(sb)],
                                   capture_output=True, text=True).stdout
            assert "SpringBoardUI.framework/SpringBoardUI" in loads, \
                "SpringBoard must LC_LOAD SpringBoardUI"
            data = sbui.read_bytes()
            assert b"XCTestConfiguration\x00" in data, "probe literal must exist in SpringBoardUI"
            assert b"This process should not be linking or loading SpringBoardUI.framework" in data
            assert data.count(b"X\x00C\x00T\x00e\x00s\x00t\x00C\x00o\x00n\x00f\x00i\x00g\x00u\x00r\x00a\x00t\x00i\x00o\x00n\x00") == 0, \
                "UTF-16 probe form unexpectedly present; ASCII-only retarget would be incomplete"
            print("[PASS] Mach-O evidence: SpringBoard LC_LOADs SpringBoardUI; "
                  "XCTestConfiguration ASCII literal present (UTF-16 absent)")

    print("ALL M30 V67 SPRINGBOARDUI LINKAGE TESTS PASS")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
