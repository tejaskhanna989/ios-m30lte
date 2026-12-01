#!/usr/bin/env python3
"""Map aarch64 Mach-O __stubs entries to imported symbol names (read-only)."""
import argparse
import json
import struct
from pathlib import Path


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def parse(path):
    b = path.read_bytes()
    magic = u32(b, 0)
    if magic != 0xfeedfacf:
        raise ValueError("not a 64-bit Mach-O")
    ncmds, sizeofcmds = u32(b, 16), u32(b, 20)
    off = 32
    sections = []
    indirect = None
    nsyms = symoff = stroff = strsize = None
    for _ in range(ncmds):
        cmd, csz = struct.unpack_from("<II", b, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            nsects = u32(b, off + 64)
            so = off + 72
            for i in range(nsects):
                sect = b[so + i * 80:so + (i + 1) * 80]
                name = sect[:16].split(b"\0")[0].decode("ascii", "replace")
                addr, size = u64(sect, 32), u64(sect, 40)
                offset, align, reloff, nreloc, flags = (
                    u32(sect, 48), u32(sect, 52), u32(sect, 56), u32(sect, 60), u32(sect, 64))
                reserved1 = u32(sect, 72)
                sections.append(dict(name=name, addr=addr, size=size, offset=offset,
                                     reserved1=reserved1))
        if cmd == 0x2:  # LC_SYMTAB
            symoff, nsyms, stroff, strsize = (u32(b, off + 8), u32(b, off + 12),
                                              u32(b, off + 16), u32(b, off + 20))
        if cmd == 0xb:  # LC_DYSYMTAB
            indirect = u32(b, off + 48)  # indirectsymoff after 6 fields? verify below
        off += csz
    # LC_DYSYMTAB layout: cmd,cmdsize, ilocal,nlocal, iext,next, iundef,nundef,
    # indirectsymoff,nindirectsyms,...
    off = 32
    for _ in range(ncmds):
        cmd, csz = struct.unpack_from("<II", b, off)
        if cmd == 0xb:
            indirect = u32(b, off + 56)
            break
        off += csz
    out = []
    for s in sections:
        if s["name"] != "__stubs":
            continue
        n = s["size"] // 12
        for i in range(n):
            idx = u32(b, indirect + (s["reserved1"] + i) * 4)
            if idx >= nsyms:
                continue
            e = b[symoff + idx * 16:symoff + (idx + 1) * 16]
            strx = u32(e, 0)
            end = b.find(b"\0", stroff + strx, stroff + strsize)
            name = b[stroff + strx:end].decode("utf-8", "replace") if end >= 0 else ""
            out.append({"addr": hex(s["addr"] + i * 12), "symbol": name,
                        "index": idx, "ordinal": s["reserved1"] + i})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", required=True, type=Path)
    ap.add_argument("--symbols", required=True, nargs="+")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    stubs = parse(a.binary)
    result = {"binary": str(a.binary), "stub_count": len(stubs), "matches": []}
    for want in a.symbols:
        for s in stubs:
            if want.lower() in s["symbol"].lower():
                result["matches"].append(s)
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
