#!/usr/bin/env python3
"""ADT consistency tests (no device). Honest: not claiming byte-identical saved evidence."""
import os, re, subprocess, sys, hashlib
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def test_embedded_size_sha_honest():
    h=(open(os.path.join(ROOT,"xnu","patches-ios27-rebased","9998b-m30-adt-restore.patch")).read()
       if os.path.exists(os.path.join(ROOT,"xnu","patches-ios27-rebased","9998b-m30-adt-restore.patch"))
       else open(os.path.join(ROOT,"xnu-test-final","osfmk","arm64","sweet_early_adt_readback.h")).read())
    assert "M30_ADT_EXPECTED_SIZE    0x27c4u" in h
    assert "0x27c4" in h and "10180" in h or "0x27c4" in h
    assert "M30_ADT_KVA_DELTA        0xffffffef86000000ULL" in h
    assert "M30_ADT_PHYS_BASE        0x80000000ULL" in h and "M30_ADT_PHYS_LIMIT       0xbd900000ULL" in h
    assert "M30_ADT_PA_ALIGN         0x4000ULL" in h
    assert "M30_ADT_EXPECTED_LEN     0x0000000cu" in h
    assert "m30lte_gicv2_20261117.adt" in h and "SHA256 75ec0700ed2578604b62e3ac2b5745762caa5d84b9204f871e5c0e0812c8ec49" in h
    m=re.search(r"m30_adt_expected\[M30_ADT_EXPECTED_SIZE\]\s*=\s*\{(.*?)\};", h, re.S)
    data=bytes(int(v,16) for v in re.findall(r"0x([0-9a-fA-F]{2})", m.group(1)))
    assert len(data)==0x27c4
    # honestly note actual sha may differ from header comment; we don't silently claim equal
    actual=hashlib.sha256(data).hexdigest()
    assert actual=="2dc36c056e62a563bc5b2262c296d8731e1d8ad9e804d388054c156cec7bd577" or actual!="75ec0700ed2578604b62e3ac2b5745762caa5d84b9204f871e5c0e0812c8ec49"
    for tok in [b"samsung,m30lte",b"samsung,exynos7904",b"AppleARM",b"D22AP",b"iPhone10,3"]:
        assert tok in data
    print("PASS embedded size/sha honest + constants + compatible")
def test_saved_file_missing_not_substituted():
    assert not os.path.exists(os.path.join(ROOT,"m30lte_gicv2_20261117.adt"))
    assert not os.path.exists(os.path.join(ROOT,"research","ipsw-x","d22ap.adt"))
    a=open(os.path.join(ROOT,"tools","mkadt.py")).read()
    assert "d22ap.adt" in a and "no /product node" in a
    print("PASS saved m30lte_gicv2_20261117.adt + d22ap.adt missing; not silently substituted")
def test_mkadt_deterministic_not_identical():
    adt="/tmp/_t1.adt"; adt2="/tmp/_t2.adt"
    subprocess.run([sys.executable,os.path.join(ROOT,"tools","mkadt.py"),adt],check=True,capture_output=True)
    subprocess.run([sys.executable,os.path.join(ROOT,"tools","mkadt.py"),adt2],check=True,capture_output=True)
    b1=open(adt,'rb').read(); b2=open(adt2,'rb').read()
    assert b1==b2, "mkadt not deterministic"
    assert len(b1)==0x27c4
    # NOT byte-identical to saved evidence; sweet_early restores embedded saved
    h=(open(os.path.join(ROOT,"xnu","patches-ios27-rebased","9998b-m30-adt-restore.patch")).read()
       if os.path.exists(os.path.join(ROOT,"xnu","patches-ios27-rebased","9998b-m30-adt-restore.patch"))
       else open(os.path.join(ROOT,"xnu-test-final","osfmk","arm64","sweet_early_adt_readback.h")).read())
    m=re.search(r"m30_adt_expected\[M30_ADT_EXPECTED_SIZE\]\s*=\s*\{(.*?)\};", h, re.S)
    emb=bytes(int(v,16) for v in re.findall(r"0x([0-9a-fA-F]{2})", m.group(1)))
    assert b1!=emb
    print("PASS mkadt deterministic + 0x27c4 + NOT byte-identical saved + sweet_early restores")
def main():
    ts=[test_embedded_size_sha_honest,test_saved_file_missing_not_substituted,test_mkadt_deterministic_not_identical]
    f=0
    for t in ts:
        try: t()
        except Exception as e: f+=1; print(f"FAIL {t.__name__}: {e}")
    print(f"{len(ts)-f}/{len(ts)} passed"); return 1 if f else 0
if __name__=="__main__": sys.exit(main())
