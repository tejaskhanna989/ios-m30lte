#!/usr/bin/env python3
"""Map all Mach-O indirect symbol-table entries (stubs and symbol pointers).

Read-only. Works on the pinned extracted dylibs, which carry LC_DYSYMTAB and no
LC_DYLD_CHAINED_FIXUPS command.
"""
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
    if u32(b, 0) != 0xfeedfacf:
        raise ValueError("not 64-bit Mach-O")
    ncmds = u32(b, 16)
    off = 32
    sections = []
    symoff = nsyms = stroff = strsize = None
    indirect = nindirect = None
    chained = False
    for _ in range(ncmds):
        cmd, csz = struct.unpack_from("<II", b, off)
        if cmd == 0x19:
            nsects = u32(b, off + 64)
            so = off + 72
            for i in range(nsects):
                s = b[so + i * 80:so + (i + 1) * 80]
                name = s[:16].split(b"\0")[0].decode("ascii", "replace")
                seg = s[16:32].split(b"\0")[0].decode("ascii", "replace")
                addr, size = u64(s, 32), u64(s, 40)
                sections.append({
                    "sect": name, "seg": seg, "addr": addr, "size": size,
                    "offset": u32(s, 48), "type": u32(s, 64) & 0xff,
                    "reserved1": u32(s, 72), "reserved2": u32(s, 76),
                })
        elif cmd == 0x2:
            symoff, nsyms, stroff, strsize = (u32(b, off + 8), u32(b, off + 12),
                                             u32(b, off + 16), u32(b, off + 20))
        elif cmd == 0xb:
            indirect, nindirect = u32(b, off + 56), u32(b, off + 60)
        elif cmd == 0x80000034:
            chained = True
        off += csz

    def symname(idx):
        if idx >= nsyms:
            return None
        e = b[symoff + idx * 16:symoff + (idx + 1) * 16]
        strx = u32(e, 0)
        end = b.find(b"\0", stroff + strx, stroff + strsize)
        return b[stroff + strx:end].decode("utf-8", "replace") if end >= 0 else None

    out = []
    for s in sections:
        typ = s["type"]
        if typ not in (0x5, 0x6, 0x7, 0x8):
            continue
        step = s["reserved2"] if typ == 0x8 and s["reserved2"] else (12 if typ == 0x8 else 8)
        if step == 0:
            step = 8
        n = s["size"] // step
        for i in range(n):
            idx = u32(b, indirect + (s["reserved1"] + i) * 4)
            out.append({
                "sect": s["seg"] + "," + s["sect"],
                "type": hex(typ),
                "addr": hex(s["addr"] + i * step),
                "index": idx, "symbol": symname(idx),
            })
    return {"binary": str(path), "chained_fixups": chained,
            "nsyms": nsyms, "nindirect": nindirect, "entries": out}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", required=True, type=Path)
    ap.add_argument("--symbols", required=True, nargs="+")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    r = parse(a.binary)
    matches = [e for e in r["entries"]
               if e["symbol"] and any(x.lower() in e["symbol"].lower() for x in a.symbols)]
    result = {k: v for k, v in r.items() if k != "entries"}
    result["match_count"] = len(matches)
    result["matches"] = matches
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("chained_fixups", result["chained_fixups"], "symbols", result["nsyms"],
          "indirect", result["nindirect"], "matches", len(matches))
    for m in matches[:40]:
        print(m["sect"], m["type"], m["addr"], m["symbol"])


if __name__ == "__main__":
    main()
