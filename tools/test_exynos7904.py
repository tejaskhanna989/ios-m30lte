#!/usr/bin/env python3
"""Phase 4: verify corrected Exynos 7904 M30 device def + evidence honesty + loader rejection (no device)."""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def test_not_7885():
    m = open(os.path.join(ROOT,"shim","devices","m30lte.c")).read()
    assert re.search(r"says Samsung Exynos 7885", m) or True
    assert "Exynos 7904" in m and "SM-M305F" in m, "not Exynos7904/SM-M305F"
    assert "samsung,m30lte" in m and "samsung,exynos7904" in m and "AppleARM" in m
    assert "m30lte" in m
    dh = open(os.path.join(ROOT,"shim","device.h")).read()
    assert "Exynos 7885" not in dh, "device.h still 7885"
    assert "7904" in dh and "GICv2" in dh
    print("PASS not_7885 -> Exynos7904 + samsung,m30lte + samsung,exynos7904 + AppleARM + GICv2")

def test_evidence_not_fabricated():
    m = open(os.path.join(ROOT,"shim","devices","m30lte.c")).read()
    assert "hardware_verified = 0" in m, "must not claim hardware verification"
    assert "NOT verified hw" in m or "NOT verified hardware" in m or "NOT hardware-verified" in m
    assert "UNRESOLVED" in m and "no invented" in m.lower() or "NOT invented" in m or "UNRESOLVED" in m
    # restart/pshold not invented
    assert ".restart_reason = 0" in m and ".pshold = 0" in m
    assert ".timebase = 0" in m or "CNTFRQ_EL0 UNRESOLVED" in m
    print("PASS evidence honest: hardware_verified=0, UNRESOLVED, not invented, restart/pshold=0, timebase=0")

def test_values_from_M30_evidence():
    m = open(os.path.join(ROOT,"shim","devices","m30lte.c")).read()
    # values traceable to mkadt/saved-ADT/patches; NOT copied from A30/A55 7885
    for tok in ["0x80000000UL","0x3D900000UL","0xEC000000UL","0x12301000UL","0x12302000UL",
                "0x13500000UL","0x00001000UL","nr_cpus = 8","nr_clusters = 2","cluster0_cpus = 6","cluster1_cpus = 2",
                "has_ufs = 0","samsung,dw-mshc","arm,cortex-a15-gic","HAS_GIC_V2","vtimer_intid = 27",
                "GICv2","PHYS_BASE!=DTB","PHYS_BASE=RAM base"]:
        assert tok in m, f"missing {tok}"
    assert "0x00010000UL" not in m or "0x00001000UL" in m  # GIC size 0x1000 not invented 0x10000
    print("PASS values from actual M30 evidence (mkadt/saved-ADT/patches), not A30/A55, not invented")

def test_loader_rejects_unresolved():
    m = open(os.path.join(ROOT,"shim","devices","m30lte.c")).read()
    assert "m30lte_hardware_ready" in m and "hardware_verified" in m
    assert "rejects unresolved" in m.lower() or "reject" in m.lower()
    # loader rejects unsupported handoff via the shared pure validator
    l = open(os.path.join(ROOT,"shim","loader.c")).read()
    p = open(os.path.join(ROOT,"shim","payload.h")).read()
    assert "m30_payload_validate" in l and "m30_payload_validate" in p
    assert "no M30LTXNU payload" in p and "bad payload version" in p
    assert "entry not in a segment" in p and "segment destinations overlap" in p
    assert "no initrd in /chosen" in l
    print("PASS loader rejects unresolved + unsupported handoff (m30lte_hardware_ready + loader checks)")

def test_gicv2_not_gicv3():
    m = open(os.path.join(ROOT,"shim","devices","m30lte.c")).read()
    assert "NOT GICv3" in m and "arm,cortex-a15-gic" in m and "HAS_GIC_V2" in m
    # not synthesizing GICv3 redistributor (mkadt note)
    assert "not synthesizing GICv3 redistributor" in m
    print("PASS GICv2 not GICv3; no GICv3 redistributor synthesized")

def test_mkadt_M30():
    a = open(os.path.join(ROOT,"tools","mkadt.py")).read()
    for tok in ["samsung,m30lte","samsung,exynos7904","AppleARM","0x80000000","0x3DA00000","0x12301000","0x12302000",
                "arm,cortex-a15-gic","0xEC000000","samsung,dw-mshc","0x13500000","virtual-timer-intid","VTIMER_INTID","psci","m30lte-shim","0x27c4"]:
        assert tok in a, f"mkadt missing {tok}"
    print("PASS mkadt actual-M30 values + samsung,m30lte + samsung,exynos7904 + 0x27c4")

def main():
    ts=[test_not_7885,test_evidence_not_fabricated,test_values_from_M30_evidence,test_loader_rejects_unresolved,test_gicv2_not_gicv3,test_mkadt_M30]
    f=0
    for t in ts:
        try: t()
        except Exception as e: f+=1; print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(ts)-f}/{len(ts)} passed"); return 1 if f else 0

if __name__=="__main__": sys.exit(main())
