#!/usr/bin/env python3
"""Offline analyzer for the Samsung signature segment in a boot image.

Given a Samsung-format boot image (see make-m30-bootimg.py --format samsung
or a stock recovery/boot image read off a device), locate the DTBH section,
the segment between DTBH and the final SEANDROIDENFORCE trailer, and report:
  - exact offsets/lengths/alignment of header, kernel, ramdisk, DTBH, segment
  - nonzero ranges and per-block entropy inside the segment
  - whether the segment contains a known digest (SHA-1/256/512, MD5) of the
    preceding image bytes or of the kernel payload (cryptographic binding)
  - the first u32 words of the segment (structure hypothesis aid)

This tool only reads a file you supply. It never writes to any device and
must only be run on privately obtained firmware images.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import struct
import sys
from collections import Counter
from pathlib import Path

TRAILER = b"SEANDROIDENFORCE"


def entropy(block: bytes) -> float:
    if not block:
        return 0.0
    counts = Counter(block)
    n = len(block)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def nonzero_ranges(data: bytes, gap: int = 32) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    start = None
    last_nonzero = -1
    for i, b in enumerate(data):
        if b:
            if start is None:
                start = i
            last_nonzero = i
        elif start is not None and i - last_nonzero >= gap:
            ranges.append((start, last_nonzero + 1))
            start = None
    if start is not None:
        ranges.append((start, last_nonzero + 1))
    return ranges


def locate(image: bytes) -> dict:
    if image[:8] != b"ANDROID!":
        raise ValueError("not an Android boot image")
    (kernel_size, _ka, ramdisk_size, _ra, _ss, _sa, _tags,
     page_size, word40, _w44) = struct.unpack_from("<10I", image, 8)
    if page_size not in (2048, 4096):
        raise ValueError(f"unexpected page size {page_size}")
    kernel_off = page_size
    ramdisk_off = kernel_off + (kernel_size + page_size - 1) // page_size * page_size
    dtbh_off = ramdisk_off + (ramdisk_size + page_size - 1) // page_size * page_size
    return {
        "kernel_off": kernel_off,
        "kernel_size": kernel_size,
        "ramdisk_off": ramdisk_off,
        "ramdisk_size": ramdisk_size,
        "dtbh_off": dtbh_off,
        "dtbh_size": word40,
        "page_size": page_size,
    }


def analyze(image: bytes) -> dict:
    loc = locate(image)
    dtbh_off, dtbh_size = loc["dtbh_off"], loc["dtbh_size"]
    if image[dtbh_off:dtbh_off + 4] != b"DTBH":
        raise ValueError("DTBH magic missing at computed offset")
    seg_start = dtbh_off + dtbh_size
    if image[seg_start:seg_start + 16] != TRAILER:
        seg_start = image.find(TRAILER, dtbh_off)
        if seg_start < 0:
            raise ValueError("signature segment magic not found after DTBH")
    # Stock Samsung images: segment starts with the magic and the file ends
    # with signature bytes (no end trailer). TWRP-built images may also carry
    # a trailing magic. Segment end = last trailer occurrence if it is
    # strictly after the segment start, else the last nonzero byte.
    last = image.rfind(TRAILER)
    if last > seg_start:
        seg_end = last
    else:
        seg_end = max(i for i, b in enumerate(image) if b) + 1
    segment = image[seg_start:seg_end]
    digests: dict[str, bool] = {}
    ranges_before = {
        "whole_preceding_image": image[:seg_start],
        "kernel_payload": image[loc["kernel_off"]:loc["kernel_off"] + loc["kernel_size"]],
        "header_page": image[:loc["page_size"]],
    }
    for name, blob in ranges_before.items():
        for algo in ("md5", "sha1", "sha256", "sha512"):
            digest = hashlib.new(algo, blob).digest()
            if digest in segment:
                digests[f"{algo}({name})"] = True
    entropy_blocks = [
        (i * 256, round(entropy(segment[i * 256:(i + 1) * 256]), 2))
        for i in range((len(segment) + 255) // 256)
    ]
    return {
        **loc,
        "segment_off": seg_start,
        "segment_len": seg_end - seg_start,
        "segment_ranges": nonzero_ranges(segment),
        "segment_head_u32": [
            hex(x) for x in struct.unpack_from(
                f"<{min(16, len(segment) // 4)}I", segment.ljust(64, b"\0")[:64])
        ] if len(segment) >= 4 else [],
        "entropy_blocks": entropy_blocks,
        "digest_matches": sorted(digests),
        "trailer_at_end": image[seg_end:seg_end + 16] == TRAILER,
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("image", type=Path)
    a = p.parse_args()
    if not a.image.is_file():
        print(f"analyze-samsung-segment: missing {a.image}", file=sys.stderr)
        return 2
    report = analyze(a.image.read_bytes())
    seg_off = report["segment_off"]
    print(f"image: kernel@{report['kernel_off']:#x} ramdisk@{report['ramdisk_off']:#x} "
          f"dtbh@{report['dtbh_off']:#x} (size {report['dtbh_size']:#x})")
    print(f"segment: off=+{seg_off:#x} len={report['segment_len']:#x} "
          f"trailer_at_end={report['trailer_at_end']}")
    print(f"segment nonzero ranges: "
          f"{[(hex(a + seg_off), hex(b + seg_off)) for a, b in report['segment_ranges'][:12]]}")
    print(f"segment head u32: {report['segment_head_u32']}")
    print(f"digest matches in segment: {report['digest_matches'] or 'none'}")
    print(f"entropy/256B: {report['entropy_blocks']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
