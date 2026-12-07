#!/usr/bin/env python3
"""ADT provenance + generation/validation/restoration consistency (no device).

These tests fail closed.  They do not accept a synthetic ADT as evidence and
they do not claim physical verification.
"""
import hashlib
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import adt_source  # noqa: E402

PATCH = os.path.join(ROOT, "xnu", "patches-ios27-rebased",
                     "9998b-m30-adt-restore.patch")
M30_ADT_SIZE = 0x27C4
PHYS_BASE = 0x80000000
PHYS_LIMIT = 0xBD900000
DONOR_SHA = "75ec0700ed2578604b62e3ac2b5745762caa5d84b9204f871e5c0e0812c8ec49"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def patch_text():
    return open(PATCH).read()


def run_mkadt(*extra):
    out = "/tmp/_t_adt_%s.adt" % (hashlib.sha256(repr(extra).encode()).hexdigest()[:8])
    subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "mkadt.py"), out, *extra],
        check=True,
        capture_output=True,
    )
    return open(out, "rb").read()


def test_authoritative_blob_and_embedded_agree():
    tracked = adt_source.tracked_adt()
    embedded, _ = adt_source.embedded_adt()
    assert len(tracked) == M30_ADT_SIZE
    assert sha(tracked) == adt_source.AUTHORITATIVE_SHA256
    assert tracked == embedded, "tracked blob != patch-embedded m30_adt_expected"
    assert adt_source.authoritative_adt() == tracked
    for tok in (b"samsung,m30lte", b"samsung,exynos7904", b"AppleARM",
                b"D22AP", b"iPhone10,3"):
        assert tok in tracked
    print("PASS authoritative blob == embedded array, 0x27c4, sha 2dc36c05")


def test_chosen_dram_matches_header_window():
    import adt
    root, _ = adt.parse(adt_source.authoritative_adt())
    chosen = next(c for c in root.children if c.name == "chosen")
    base = struct.unpack("<Q", chosen.prop("dram-base"))[0]
    size = struct.unpack("<Q", chosen.prop("dram-size"))[0]
    assert base == PHYS_BASE, hex(base)
    assert base + size == PHYS_LIMIT, hex(base + size)
    # The header constants must describe the same window.
    h = patch_text()
    assert "M30_ADT_PHYS_BASE        0x80000000ULL" in h
    assert "M30_ADT_PHYS_LIMIT       0xbd900000ULL" in h
    print("PASS /chosen dram window matches M30_ADT_PHYS_BASE/LIMIT")


def test_patch_comment_provenance_is_true():
    h = patch_text()
    # The authoritative array hash must be stated...
    assert adt_source.AUTHORITATIVE_SHA256 in h
    # ...and the donor must be described as a separate reference, not the source.
    assert DONOR_SHA in h
    assert "donor m30lte_gicv2_20261117.adt" in h
    # The old false claim must be gone.
    assert "Byte-identical to m30lte_gicv2_20261117.adt" not in h
    # Constants the restore relies on.
    assert "M30_ADT_EXPECTED_SIZE    0x27c4u" in h
    assert "M30_ADT_KVA_DELTA        0xffffffef86000000ULL" in h
    assert "M30_ADT_PA_ALIGN         0x4000ULL" in h
    assert "M30_ADT_EXPECTED_LEN     0x0000000cu" in h
    # Restore must refuse a length that is not the authoritative size.
    assert "dt_size != M30_ADT_EXPECTED_SIZE" in h
    print("PASS patch provenance comment truthful + restore length guard present")


def test_mkadt_defaults_to_authoritative():
    auth = adt_source.authoritative_adt()
    default = run_mkadt()
    assert default == auth, "mkadt default must emit the authoritative ADT"
    assert sha(default) == adt_source.AUTHORITATIVE_SHA256
    print("PASS mkadt default == authoritative (byte-identical)")


def test_mkadt_synthetic_is_deterministic_and_not_authoritative():
    auth = adt_source.authoritative_adt()
    s1 = run_mkadt("--synthetic")
    s2 = run_mkadt("--synthetic")
    assert s1 == s2, "synthetic mkadt is not deterministic"
    assert s1 != auth, "synthetic ADT must never claim to be authoritative"
    assert len(s1) == M30_ADT_SIZE
    import adt
    root, _ = adt.parse(s1)
    chosen = next(c for c in root.children if c.name == "chosen")
    base = struct.unpack("<Q", chosen.prop("dram-base"))[0]
    size = struct.unpack("<Q", chosen.prop("dram-size"))[0]
    assert base == PHYS_BASE and base + size == PHYS_LIMIT, (hex(base), hex(size))
    q = run_mkadt("--qemu")
    assert q != auth and len(q) == M30_ADT_SIZE
    print("PASS synthetic deterministic, window-correct, clearly != authoritative")


def test_ramdisk_augmentation_is_outside_restore_range():
    """The pre-parser restore only rewrites 0x27c4 bytes.

    A RAMDisk memory-map entry makes the packaged ADT longer, so the kernel's
    ``dt_size != M30_ADT_EXPECTED_SIZE`` guard must make it skip the rewrite.
    This test records that fact so nobody 'fixes' the guard into a prefix write.
    """
    import mkpayload
    import adt
    auth = adt_source.authoritative_adt()
    aug = mkpayload.add_ramdisk_to_adt(auth, 0x90000000, 0x4000)
    assert len(aug) != M30_ADT_SIZE, "augmented ADT unexpectedly same length"
    assert aug[:M30_ADT_SIZE] != auth[:M30_ADT_SIZE], (
        "augmentation would be safe to prefix-restore; update this test"
    )
    root, _ = adt.parse(aug)
    chosen = next(c for c in root.children if c.name == "chosen")
    mmap = next(c for c in chosen.children if c.name == "memory-map")
    assert mmap.prop("RAMDisk") is not None
    print("PASS augmented ADT is longer than restore range (restore guard required)")


def test_donor_not_substituted():
    for name in ("m30lte_gicv2_20261117.adt", "d22ap.adt"):
        hits = []
        for base in (ROOT,):
            for r, _dirs, files in os.walk(base):
                if name in files:
                    hits.append(os.path.join(r, name))
        assert not hits, f"{name} unexpectedly present: {hits}"
    src = open(os.path.join(ROOT, "tools", "mkadt.py")).read()
    assert "d22ap.adt" in src and "no /product node" in src
    print("PASS donor files absent; synthetic generation does not substitute them")


def main():
    tests = [
        test_authoritative_blob_and_embedded_agree,
        test_chosen_dram_matches_header_window,
        test_patch_comment_provenance_is_true,
        test_mkadt_defaults_to_authoritative,
        test_mkadt_synthetic_is_deterministic_and_not_authoritative,
        test_ramdisk_augmentation_is_outside_restore_range,
        test_donor_not_substituted,
    ]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as e:  # noqa: BLE001 - test runner
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
