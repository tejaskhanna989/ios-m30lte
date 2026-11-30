#!/usr/bin/env python3
"""Final facts: GOT chain resolution + dyld4 relative ObjC ivar lookup.

Read-only over the pinned dyld cache set. No device access, no writes to caches.
"""
import argparse
import bisect
import json
import struct
from pathlib import Path


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def i32(b, o):
    return struct.unpack_from("<i", b, o)[0]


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


class CacheSet:
    def __init__(self, cache_dir):
        self.caches = []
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
                addr, size, fo = struct.unpack_from("<QQQ", b, o)
                ip, mp = struct.unpack_from("<II", b, o + 24)
                maps.append((addr, size, fo, ip, mp))
            self.caches.append({"name": p.name, "b": b, "maps": maps})

    def locate(self, addr):
        for c in self.caches:
            for base, size, fo, ip, mp in c["maps"]:
                if base <= addr < base + size:
                    return c, fo + (addr - base), ip, mp
        return None, None, None, None

    def read(self, addr, n):
        c, fo, _, _ = self.locate(addr)
        if c is None or fo + n > len(c["b"]):
            return None
        return c["b"][fo:fo + n]

    def u64(self, addr):
        b = self.read(addr, 8)
        return u64(b, 0) if b else None

    def cstr(self, addr, limit=256):
        b = self.read(addr, limit)
        if b is None:
            return None
        end = b.find(b"\0")
        return b[:end].decode("utf-8", "replace") if end >= 0 else None

    def find_string(self, s):
        out = []
        needle = s.encode() + b"\0"
        for c in self.caches:
            pos = 0
            while True:
                i = c["b"].find(needle, pos)
                if i < 0:
                    break
                for base, size, fo, ip, mp in c["maps"]:
                    if fo <= i < fo + size:
                        out.append((c["name"], base + (i - fo)))
                        break
                pos = i + 1
        return out


def exact_lookup(syms, addr):
    keys = [s[0] for s in syms]
    i = bisect.bisect_left(keys, addr)
    names = []
    while i < len(syms) and syms[i][0] == addr:
        names.append(syms[i][1])
        i += 1
    return names


def follow_chain(cs, syms, raw):
    """Follow GOT stubs until an exact symbol or an unmappable target."""
    hops = []
    ptr = raw
    for depth in range(12):
        rec = {"depth": depth, "value": hex(ptr)}
        mapped = None
        for cand in (ptr, ptr - (1 << 41), ptr & ((1 << 48) - 1),
                     ptr - (1 << 37), ptr - (1 << 40)):
            c, fo, ip, mp = cs.locate(cand)
            if c is not None:
                mapped = (cand, c, fo, ip, mp)
                break
        if mapped is None:
            rec["result"] = "unmapped"
            hops.append(rec)
            break
        cand, c, fo, ip, mp = mapped
        rec["mapped_vm"] = hex(cand)
        rec["cache"] = c["name"]
        rec["fileoff"] = hex(fo)
        rec["prot"] = [ip, mp]
        ex = exact_lookup(syms, cand)
        if ex:
            rec["result"] = "exact_symbol"
            rec["symbols"] = ex[:16]
            hops.append(rec)
            break
        b = cs.read(cand, 12)
        if b and len(b) == 12:
            adrp, ldr, br = struct.unpack_from("<III", b, 0)
            if (adrp & 0x9f000000) == 0x90000000 and (ldr & 0xffc00000) == 0xf9400000 and br == 0xd61f0200:
                immlo = (adrp >> 29) & 3
                immhi = (adrp >> 5) & 0x7ffff
                imm = (immhi << 2) | immlo
                if imm & (1 << 20):
                    imm -= (1 << 21)
                page = (cand & ~0xfff) + (imm << 12)
                slot = page + (((ldr >> 10) & 0xfff) * 8)
                rec["stub_slot"] = hex(slot)
                nxt = cs.u64(slot)
                if nxt is None:
                    rec["result"] = "slot_unmapped"
                    hops.append(rec)
                    break
                rec["slot_raw"] = hex(nxt)
                hops.append(rec)
                ptr = nxt
                continue
        rec["result"] = "mapped_no_symbol_not_stub"
        hops.append(rec)
        break
    return hops


def resolve_ivar(cs, class_name, target_offset):
    out = {"class_name": class_name, "target_offset": target_offset,
           "string_sites": [], "class_candidates": []}
    sites = cs.find_string(class_name)
    out["string_sites"] = [[n, hex(a)] for n, a in sites]
    import numpy as np
    for cname, name_addr in sites:
        # Scan caches that plausibly hold the class: .01 plus all dylddata.
        for c in cs.caches:
            if ".01" not in c["name"] and "dylddata" not in c["name"]:
                continue
            for base, size, fo, ip, mp in c["maps"]:
                if size < 64 or size % 4:
                    continue
                seg = c["b"][fo:fo + size]
                arr = np.frombuffer(seg, dtype="<i4")
                # name field of relative class_ro_t is at ro+16 => field VM F = ro+16.
                # target: F + int32(F) == name_addr  =>  int32(F) == name_addr - F.
                field_vms = base + np.arange(len(arr), dtype=np.int64) * 4
                hits = np.nonzero(field_vms + arr.astype(np.int64) == name_addr)[0]
                for h in hits[:200]:
                    field_vm = int(field_vms[h])
                    ro = field_vm - 16
                    rec = {"cache": c["name"], "name_field_vm": hex(field_vm),
                           "class_ro_vm": hex(ro)}
                    # ivars relative field at ro+32
                    iv_raw = cs.read(ro + 32, 4)
                    if iv_raw is None:
                        rec["error"] = "no ivars field"
                        out["class_candidates"].append(rec)
                        continue
                    iv_addr = (ro + 32) + i32(iv_raw, 0)
                    rec["ivars_vm"] = hex(iv_addr)
                    hdr = cs.read(iv_addr, 8)
                    if hdr is None:
                        rec["error"] = "ivars header unmapped"
                        out["class_candidates"].append(rec)
                        continue
                    entsize, count = u32(hdr, 0), u32(hdr, 4)
                    if entsize not in (20, 32) or count > 2000:
                        # try legacy layout: first word = count
                        count = u32(hdr, 0)
                        entsize = 32 if count <= 2000 else 0
                    rec["entsize"] = entsize
                    rec["ivar_count"] = count
                    ivars = []
                    if entsize in (20, 32):
                        for i in range(min(count, 2000)):
                            e = cs.read(iv_addr + 8 + i * entsize, entsize)
                            if e is None:
                                break
                            if entsize == 20:
                                off_field = iv_addr + 8 + i * 20
                                op = cs.read(off_field + i32(e, 0), 4)
                                off = u32(op, 0) if op else None
                                nptr = off_field + 4 + i32(e, 4)
                                tptr = off_field + 8 + i32(e, 8)
                                align, size = u32(e, 12), u32(e, 16)
                            else:
                                op = cs.read(u64(e, 0) & ((1 << 48) - 1), 4)
                                off = u32(op, 0) if op else None
                                nptr = u64(e, 8) & ((1 << 48) - 1)
                                tptr = u64(e, 16) & ((1 << 48) - 1)
                                align, size = u32(e, 24), u32(e, 28)
                            ivars.append({
                                "offset": off,
                                "name": cs.cstr(nptr, 128),
                                "type": cs.cstr(tptr, 128),
                                "alignment": align, "size": size,
                            })
                    rec["ivars"] = ivars
                    rec["match"] = [x for x in ivars if x["offset"] == target_offset]
                    out["class_candidates"].append(rec)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache-dir", required=True, type=Path)
    ap.add_argument("--symbols", required=True, type=Path)
    ap.add_argument("--pointers", required=True, nargs="+")
    ap.add_argument("--class-name", required=True)
    ap.add_argument("--offset", required=True, type=int)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    cs = CacheSet(a.cache_dir)
    syms = load_symbols(a.symbols)
    result = {
        "cache_count": len(cs.caches),
        "symbol_count": len(syms),
        "chains": {p: follow_chain(cs, syms, int(p, 16)) for p in a.pointers},
        "ivar": resolve_ivar(cs, a.class_name, a.offset),
    }
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    for p, hops in result["chains"].items():
        print("CHAIN", p)
        for h in hops:
            print(" ", h.get("depth"), h.get("value"), "->", h.get("mapped_vm"),
                  h.get("result"), h.get("symbols", "")[:2])
    print("IVAR candidates", len(result["ivar"]["class_candidates"]))
    for c in result["ivar"]["class_candidates"]:
        print(" ", c.get("class_ro_vm"), "entsize", c.get("entsize"),
              "count", c.get("ivar_count"), "MATCH", c.get("match"))


if __name__ == "__main__":
    main()
