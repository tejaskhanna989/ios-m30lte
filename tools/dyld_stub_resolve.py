#!/usr/bin/env python3
"""Resolve dyld GOT-indirect stubs to their exact runtime targets.

For each stub VM address, read the 12-byte `adrp x16,page; ldr x16,[x16,#imm]; br x16`
sequence, compute the GOT slot VM address, read the 8-byte pointer from the
appropriate cache subcache, and symbolicate the pointer with the companion's
exact local-symbol table. Read-only: no writes to any cache file.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def load_symbols(path):
    b = Path(path).read_bytes()
    ls = u32(b, 72)
    n_off, n_cnt, s_off, s_size = struct.unpack_from("<IIII", b, ls)
    syms = []
    for i in range(n_cnt):
        strx, ntype, sect, desc, value = struct.unpack_from("<IBBHQ", b, ls + n_off + i * 16)
        if strx >= s_size:
            continue
        end = b.find(b"\0", ls + s_off + strx, ls + s_off + s_size)
        if end < 0:
            continue
        syms.append((value, b[ls + s_off + strx:end].decode("utf-8", "replace")))
    syms.sort()
    return syms


def lookup(syms, addr):
    import bisect
    keys = [s[0] for s in syms]
    i = bisect.bisect_right(keys, addr) - 1
    if i < 0:
        return None, None, None
    base, name = syms[i]
    return name, hex(base), addr - base


def load_caches(cache_dir):
    caches = []
    for p in sorted(cache_dir.glob("dyld_shared_cache_arm64*")):
        if p.name.endswith(".symbols"):
            continue
        b = p.read_bytes()
        if not b.startswith(b"dyld_v"):
            continue
        mo, mc = u32(b, 16), u32(b, 20)
        maps = []
        for i in range(mc):
            o = mo + i * 32
            if o + 32 > len(b):
                break
            addr, size, fileoff = struct.unpack_from("<QQQ", b, o)
            maxp, initp = struct.unpack_from("<II", b, o + 24)
            maps.append((addr, size, fileoff, initp, maxp))
        caches.append({"path": p, "bytes": b, "maps": maps,
                       "sha256": hashlib.sha256(b).hexdigest()})
    return caches


def addr_to_fileoff(caches, addr):
    for c in caches:
        for base, size, fo, initp, maxp in c["maps"]:
            if base <= addr < base + size:
                return c, fo + (addr - base), initp, maxp
    return None, None, None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", required=True, type=Path)
    ap.add_argument("--cache-dir", required=True, type=Path)
    ap.add_argument("--stubs", required=True, nargs="+")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    syms = load_symbols(a.symbols)
    caches = load_caches(a.cache_dir)
    out = {"symbols_sha256": hashlib.sha256(Path(a.symbols).read_bytes()).hexdigest(),
           "symbol_count": len(syms), "caches": [
               {"path": c["path"].name, "sha256": c["sha256"],
                "maps": [[hex(x[0]), hex(x[1]), hex(x[2]), x[3], x[4]] for x in c["maps"]]}
               for c in caches], "stubs": []}

    for h in a.stubs:
        va = int(h, 16)
        c, fo, initp, maxp = addr_to_fileoff(caches, va)
        rec = {"stub_vm": hex(va), "stub_cache": c["path"].name if c else None,
               "stub_fileoff": hex(fo) if fo is not None else None}
        if c is None or fo + 12 > len(c["bytes"]):
            rec["error"] = "stub not mapped"
            out["stubs"].append(rec)
            continue
        sb = c["bytes"][fo:fo + 12]
        rec["stub_bytes"] = sb.hex()
        adrp = struct.unpack_from("<I", sb, 0)[0]
        ldr = struct.unpack_from("<I", sb, 4)[0]
        br = struct.unpack_from("<I", sb, 8)[0]
        rec["instructions"] = [hex(adrp), hex(ldr), hex(br)]
        if (adrp & 0x9f000000) != 0x90000000 or (ldr & 0xffc00000) != 0xf9400000 or br != 0xd61f0200:
            rec["error"] = "not a 3-instruction GOT stub"
            out["stubs"].append(rec)
            continue
        # adrp Xd, label: immlo (bits 30:29), immhi (bits 23:5), page = PC + (imm<<12)
        immlo = (adrp >> 29) & 3
        immhi = (adrp >> 5) & 0x7ffff
        imm = (immhi << 2) | immlo
        if imm & (1 << 20):
            imm -= (1 << 21)
        page = (va & ~0xfff) + (imm << 12)
        # ldr Xt,[Xn,#imm]: imm12 = bits 21:10, scale 8 for 64-bit ldr
        slot = page + (((ldr >> 10) & 0xfff) * 8)
        rec["got_page"] = hex(page)
        rec["got_slot_vm"] = hex(slot)
        gc, gfo, ginitp, gmaxp = addr_to_fileoff(caches, slot)
        rec["got_cache"] = gc["path"].name if gc else None
        rec["got_fileoff"] = hex(gfo) if gfo is not None else None
        rec["got_initProt"] = ginitp
        rec["got_maxProt"] = gmaxp
        if gc is None or gfo + 8 > len(gc["bytes"]):
            rec["error"] = "GOT slot not mapped"
            out["stubs"].append(rec)
            continue
        ptr = u64(gc["bytes"], gfo)
        rec["pointer_raw"] = hex(ptr)
        # arm64e pointer authentication stores signature bits above bit 47.
        ptr &= (1 << 48) - 1
        rec["target_vm"] = hex(ptr)
        cands = [ptr, ptr - (1 << 37), ptr - (1 << 41), ptr & ((1 << 43) - 1),
                 ptr & ((1 << 36) - 1), ptr - (1 << 40), ptr - (1 << 39)]
        chosen = None
        for cand in cands:
            gc2, _, _, _ = addr_to_fileoff(caches, cand)
            nm, bs, of = lookup(syms, cand)
            rec.setdefault("candidates", []).append({
                "vm": hex(cand), "mapped": gc2 is not None,
                "symbol": nm, "base": bs, "offset": of,
            })
            if gc2 is not None and chosen is None:
                chosen = (cand, nm, bs, of)
        if chosen is None:
            cand = ptr - (1 << 37)
            nm, bs, of = lookup(syms, cand)
            chosen = (cand, nm, bs, of)
        rec["resolved_vm"] = hex(chosen[0])
        rec["target_symbol"] = chosen[1]
        rec["target_symbol_base"] = chosen[2]
        rec["target_offset"] = chosen[3]
        out["stubs"].append(rec)

    a.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    for r in out["stubs"]:
        print(r["stub_vm"], "->", r.get("target_vm"), r.get("target_symbol"),
              "+", r.get("target_offset"), r.get("error", ""))


if __name__ == "__main__":
    main()
