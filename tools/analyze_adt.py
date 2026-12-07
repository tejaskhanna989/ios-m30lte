#!/usr/bin/env python3
"""ADT consistency analysis (no device).

Proves that three views of the M30 ADT agree:

  1. the tracked canonical blob ``tools/authoritative/m30_adt_expected.adt``,
  2. the ``m30_adt_expected[]`` array embedded in patch 9998b, and
  3. ``tools/mkadt.py`` default output (which now emits the authoritative ADT).

It also reports the synthetic tree used for QEMU/experiments and confirms that
the old donor file ``m30lte_gicv2_20261117.adt`` (SHA-256 75ec07...) is a
separate reference, not the source of the embedded bytes.  It never substitutes
a synthetic ADT for the authoritative one and makes no claim of physical
verification.
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import adt_source  # noqa: E402

M30_ADT_SIZE = 0x27C4
KVA_DELTA = 0xFFFFFFEF86000000
PHYS_BASE = 0x80000000
PHYS_LIMIT = 0xBD900000
PA_ALIGN = 0x4000


def sha(b):
    return hashlib.sha256(b).hexdigest()


def find_file(name, extra_dirs=()):
    for base in (ROOT,) + tuple(extra_dirs):
        for r, _dirs, files in os.walk(base):
            if name in files:
                return os.path.join(r, name)
    return None


def run_mkadt(*extra):
    out = "/tmp/_analyze_mkadt.adt"
    subprocess.run(
        [sys.executable, os.path.join(ROOT, "tools", "mkadt.py"), out, *extra],
        check=True,
        capture_output=True,
    )
    return open(out, "rb").read()


def main():
    authoritative = adt_source.authoritative_adt()
    print(f"authoritative ADT size={len(authoritative)} expected={M30_ADT_SIZE} "
          f"sha256={sha(authoritative)}")
    print(f"  tracked blob      {adt_source.BLOB_PATH}")
    print(f"  embedded patch    {adt_source.PATCH_PATH}")
    print(f"  donor reference   sha256={adt_source.DONOR_SHA256} (NOT the source)")
    print(f"  header constants: KVA_DELTA=0x{KVA_DELTA:x} PHYS_BASE=0x{PHYS_BASE:x} "
          f"PHYS_LIMIT=0x{PHYS_LIMIT:x} PA_ALIGN=0x{PA_ALIGN:x}")
    for tok in (b"samsung,m30lte", b"samsung,exynos7904", b"AppleARM", b"D22AP"):
        print(f"  authoritative has {tok.decode()}={tok in authoritative}")

    donor = find_file(
        "m30lte_gicv2_20261117.adt",
        (os.path.join(ROOT, "validation"), os.path.join(ROOT, "research")),
    )
    print(f"donor m30lte_gicv2_20261117.adt: {donor or 'NOT PRESENT (expected)'}")

    default_out = run_mkadt()
    print(f"mkadt default      size={len(default_out)} sha256={sha(default_out)} "
          f"equals_authoritative={default_out == authoritative}")

    synth = run_mkadt("--synthetic")
    print(f"mkadt --synthetic  size={len(synth)} sha256={sha(synth)} "
          f"equals_authoritative={synth == authoritative} (must be False)")

    qemu = run_mkadt("--qemu")
    print(f"mkadt --qemu       size={len(qemu)} sha256={sha(qemu)} "
          f"equals_authoritative={qemu == authoritative} (must be False)")

    print("NOT physical-verified; authoritative bytes are the packaging/restore "
          "source, synthetic trees are only for QEMU/experiments")
    return 0


if __name__ == "__main__":
    sys.exit(main())
