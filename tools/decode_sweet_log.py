#!/usr/bin/env python3
"""Decode the persistent console log ring written by 0047-sweet-persistent-console-log.

The kernel keeps the last 4 MiB of console output in a ring and flushes it to
the last 4 MiB + 512 B of the root UFS partition. Block 0 of that region is:

  char magic[8] = "SWEETLOG"; u32 version=1; u32 size; u64 total; u64 seq

Ring byte n lives at offset n % size. `total` counts every byte ever written,
so the oldest retained byte is at `total % size` and the newest just before it.

  decode_sweet_log.py REGION.bin [--raw OUT] [--grep PATTERN]
"""
import argparse
import re
import struct
import sys

HEADER = struct.Struct('<8sIIQQ')
MAGICS = (b'SWEETLOG', b'A5XLOG1\0')  # 0047 sweet_ufs, 0110 a5xelte


def parse(region):
    magic, version, size, total, seq = HEADER.unpack_from(region, 0)
    if magic not in MAGICS:
        raise SystemExit(f'not a persistent log region (magic {magic!r})')
    if version != 1:
        raise SystemExit(f'unsupported log version {version}')
    ring = region[512:512 + size]
    if len(ring) != size:
        raise SystemExit(f'truncated ring: {len(ring)} of {size}')
    return dict(version=version, size=size, total=total, seq=seq, ring=ring)


def contents(info):
    """Return the ring rotated to chronological order."""
    ring, total = info['ring'], info['total']
    start = total % info['size']
    if total <= info['size']:
        return ring[:total]
    return ring[start:] + ring[:start]


TEXT = re.compile(rb'[\t\n\x20-\x7e]+')


def text_lines(data):
    for m in TEXT.finditer(data):
        for line in m.group().decode('ascii', 'replace').splitlines():
            if line.strip():
                yield line


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('region')
    ap.add_argument('--raw', help='write the chronological ring bytes here')
    ap.add_argument('--grep', help='only print lines matching this regex')
    a = ap.parse_args()
    info = parse(open(a.region, 'rb').read())
    data = contents(info)
    print(f"# SWEETLOG seq={info['seq']} total={info['total']} "
          f"ring={info['size']} retained={len(data)}", file=sys.stderr)
    if a.raw:
        open(a.raw, 'wb').write(data)
    pattern = re.compile(a.grep) if a.grep else None
    for line in text_lines(data):
        if not pattern or pattern.search(line):
            print(line)


if __name__ == '__main__':
    main()
