#!/usr/bin/env python3
"""Locate and validate the authoritative M30 ADT.

The canonical bytes live in ``tools/authoritative/m30_adt_expected.adt`` (a
tracked 10,180-byte blob).  The same array is embedded in the kernel through
``xnu/patches-ios27-rebased/9998b-m30-adt-restore.patch``.  This module makes
those two sources agree and refuses to return unverified bytes.

Provenance (see NOTES.md):
  * 2dc36c05... = SHA-256 of the authoritative 10,180-byte embedded array.
  * 75ec0700... = the old donor file
    ``validation/xnu-handoff-fix/.../inputs/m30lte_gicv2_20261117.adt``
    (D22AP primary; differs from the authoritative array only in the ordering
    of the root ``compatible`` property).  It is a reference, NOT the source.
"""
import hashlib
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

AUTHORITATIVE_SHA256 = "2dc36c056e62a563bc5b2262c296d8731e1d8ad9e804d388054c156cec7bd577"
AUTHORITATIVE_LEN = 0x27C4  # 10,180 bytes
DONOR_SHA256 = "75ec0700ed2578604b62e3ac2b5745762caa5d84b9204f871e5c0e0812c8ec49"

BLOB_PATH = os.path.join(ROOT, "tools", "authoritative", "m30_adt_expected.adt")
SHA_PATH = os.path.join(ROOT, "tools", "authoritative", "m30_adt_expected.sha256")
PATCH_PATH = os.path.join(
    ROOT, "xnu", "patches-ios27-rebased", "9998b-m30-adt-restore.patch"
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_header():
    """Return the text of the header/patch that embeds ``m30_adt_expected``."""
    candidates = [
        PATCH_PATH,
        os.path.join(ROOT, "xnu-test-final", "osfmk", "arm64",
                     "sweet_early_adt_readback.h"),
        os.path.join(ROOT, "xnu-clean", "osfmk", "arm64",
                     "sweet_early_adt_readback.h"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return open(p).read()
    raise FileNotFoundError("sweet_early_adt_readback.h / patch 9998b not found")


def embedded_adt_from_text(text):
    """Extract the ``m30_adt_expected[]`` byte array from patch/header text."""
    m = re.search(
        r"m30_adt_expected\[M30_ADT_EXPECTED_SIZE\]\s*=\s*\{(.*?)\};", text, re.S
    )
    assert m, "m30_adt_expected not found"
    body = m.group(1)
    vals = re.findall(r"0x([0-9a-fA-F]{2})", body)
    return bytes(int(v, 16) for v in vals)


def embedded_adt():
    """Return ``(bytes, header_text)`` for the embedded authoritative array."""
    text = read_header()
    data = embedded_adt_from_text(text)
    return data, text


def tracked_adt():
    """Return the tracked canonical blob, validated against its checksum."""
    if not os.path.exists(BLOB_PATH):
        raise FileNotFoundError(BLOB_PATH)
    data = open(BLOB_PATH, "rb").read()
    got = sha256(data)
    assert len(data) == AUTHORITATIVE_LEN, (
        f"authoritative ADT is {len(data)} bytes, expected {AUTHORITATIVE_LEN}"
    )
    assert got == AUTHORITATIVE_SHA256, (
        f"authoritative ADT SHA-256 is {got}, expected {AUTHORITATIVE_SHA256}"
    )
    return data


def authoritative_adt():
    """Return the canonical ADT and prove the tracked blob and embedded array agree.

    This is the only accessor callers should use when they need the ADT bytes.
    It fails closed: a missing, truncated, or divergent source is an error, not
    a silent fallback to synthetic bytes.
    """
    tracked = tracked_adt()
    embedded, _ = embedded_adt()
    assert len(embedded) == AUTHORITATIVE_LEN, (
        f"embedded ADT is {len(embedded)} bytes, expected {AUTHORITATIVE_LEN}"
    )
    assert sha256(embedded) == AUTHORITATIVE_SHA256, (
        "embedded ADT SHA-256 is %s, expected %s"
        % (sha256(embedded), AUTHORITATIVE_SHA256)
    )
    assert tracked == embedded, (
        "tracked authoritative ADT differs from the array embedded in patch 9998b"
    )
    return tracked


if __name__ == "__main__":
    a = authoritative_adt()
    print(f"authoritative ADT: {len(a)} bytes sha256={sha256(a)}")
    print(f"tracked blob     : {BLOB_PATH}")
    print(f"embedded patch   : {PATCH_PATH}")
