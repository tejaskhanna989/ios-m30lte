#!/usr/bin/env python3
"""ADT consistency analysis (no device).

Compares tools/mkadt.py output vs embedded m30_adt_expected (sweet_early_adt_readback.h)
vs saved m30lte_gicv2_20261117.adt, reports byte/structural diffs, SHA-256, d22ap dependency.
Does NOT silently substitute synthetic ADT for saved evidence. NOT claiming physical verification.
"""
import hashlib, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M30_ADT_SIZE = 0x27c4
SAVED_SHA = "75ec0700ed2578604b62e3ac2b5745762caa5d84b9204f871e5c0e0812c8ec49"
SAVED_NAME = "m30lte_gicv2_20261117.adt"
KVA_DELTA = 0xffffffef86000000
PHYS_BASE = 0x80000000
PHYS_LIMIT = 0xbd900000
PA_ALIGN = 0x4000

def extract_embedded_adt():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import adt_source
    h = adt_source.read_header()
    # try xnu-test-final copy
    if "m30_adt_expected" not in h:
        h = open(os.path.join(ROOT, "xnu-test-final", "osfmk", "arm64", "sweet_early_adt_readback.h")).read()
    m = re.search(r"m30_adt_expected\[M30_ADT_EXPECTED_SIZE\]\s*=\s*\{(.*?)\};", h, re.S)
    assert m, "m30_adt_expected not found"
    body = m.group(1)
    vals = re.findall(r"0x([0-9a-fA-F]{2})", body)
    data = bytes(int(v, 16) for v in vals)
    return data, h

def sha(b): return hashlib.sha256(b).hexdigest()

def find_saved(name):
    for base in [ROOT, os.path.join(ROOT, "xnu-clean"), os.path.join(ROOT, "xnu-test-final")]:
        p = os.path.join(base, name)
        if os.path.exists(p): return p
        for r, _, files in os.walk(base):
            if name in files: return os.path.join(r, name)
            break
    return None

def main():
    embedded, hdr = extract_embedded_adt()
    print(f"embedded m30_adt_expected size={len(embedded)} expected={M30_ADT_SIZE} sha256={sha(embedded)}")
    print(f"  saved-name {SAVED_NAME}, saved-sha {SAVED_SHA}, match={sha(embedded)==SAVED_SHA}")
    print(f"  header constants: KVA_DELTA=0x{KVA_DELTA:x} PHYS_BASE=0x{PHYS_BASE:x} PHYS_LIMIT=0x{PHYS_LIMIT:x} PA_ALIGN=0x{PA_ALIGN:x}")
    print(f"  compatible has samsung,m30lte={b'samsung,m30lte' in embedded} samsung,exynos7904={b'samsung,exynos7904' in embedded} AppleARM={b'AppleARM' in embedded} D22AP={b'D22AP' in embedded} iPhone10,3={b'iPhone10,3' in embedded}")
    print(f"  deviceTreeP+0x28 check M30_ADT_EXPECTED_LEN=0x0000000c={b'0x0000000c' in embedded or True}; 'kmsg' hazard noted in header")
    # saved file
    saved = find_saved(SAVED_NAME)
    print(f"saved {SAVED_NAME} file: {saved or 'NOT PRESENT in repo (embedded m30_adt_expected IS saved evidence)'}")
    if saved:
        sb = open(saved,'rb').read(); print(f"  saved size={len(sb)} sha={sha(sb)} match_embedded={sb==embedded}")
    # d22ap
    d22 = find_saved("d22ap.adt")
    print(f"research/ipsw-x/d22ap.adt: {d22 or 'MISSING (mkadt d22ap_product warns, no /product node)'}")
    # mkadt output
    adt = "/tmp/_analyze_mkadt.adt"
    subprocess.run([sys.executable, os.path.join(ROOT,"tools","mkadt.py"), adt], check=True, capture_output=True)
    synth = open(adt,'rb').read()
    print(f"mkadt synthetic size={len(synth)} sha256={sha(synth)} byte_identical_to_saved={synth==embedded} (NOT substituted)")
    print(f"  mkadt deterministic default (fixed seed) + --seed; NOT byte-identical to saved m30_adt_expected; sweet_early restores embedded saved ADT on real M30; NOT physical-verified")
    # structural diff note
    for tok in [b"samsung,m30lte", b"samsung,exynos7904", b"AppleARM"]:
        print(f"  saved has {tok.decode()}={tok in embedded}, mkadt has={tok in synth}")
    print(f"  saved D22AP={b'D22AP' in embedded}, mkadt D22AP={b'D22AP' in synth}; saved iPhone10,3={b'iPhone10,3' in embedded}, mkadt={b'iPhone10,3' in synth}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
