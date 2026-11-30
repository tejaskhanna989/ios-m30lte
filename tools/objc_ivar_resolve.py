#!/usr/bin/env python3
"""Resolve an Objective-C class ivar by offset from a pinned dyld cache set.

Read-only. Scans all cache files for the class-name string, finds the class_ro_t
that references it, and prints every ivar with its byte offset, name and type.
"""
import argparse
import json
import struct
from pathlib import Path


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def mask(p):
    return p & ((1 << 48) - 1)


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
            self.caches.append({"p": p, "b": b, "maps": maps})

    def locate(self, addr):
        for c in self.caches:
            for base, size, fo, ip, mp in c["maps"]:
                if base <= addr < base + size:
                    return c, fo + (addr - base)
        return None, None

    def read(self, addr, n):
        c, fo = self.locate(addr)
        if c is None or fo + n > len(c["b"]):
            return None
        return c["b"][fo:fo + n]

    def cstr(self, addr, limit=256):
        b = self.read(addr, limit)
        if b is None:
            return None
        end = b.find(b"\0")
        return b[:end].decode("utf-8", "replace") if end >= 0 else None

    def find_string_addrs(self, s):
        out = []
        target = s.encode() + b"\0"
        for c in self.caches:
            pos = 0
            while True:
                i = c["b"].find(target, pos)
                if i < 0:
                    break
                out.append((c, i))
                pos = i + 1
        res = []
        for c, i in out:
            for base, size, fo, ip, mp in c["maps"]:
                if fo <= i < fo + size:
                    res.append(base + (i - fo))
                    break
        return sorted(set(res))

    def find_pointer_refs(self, ptr):
        out = []
        needle = struct.pack("<Q", ptr)
        for c in self.caches:
            pos = 0
            while True:
                i = c["b"].find(needle, pos)
                if i < 0:
                    break
                for base, size, fo, ip, mp in c["maps"]:
                    if fo <= i < fo + size:
                        out.append(base + (i - fo))
                        break
                pos = i + 1
        # Also scan for PAC-signed pointers whose low 48 bits match.
        for c in self.caches:
            for base, size, fo, ip, mp in c["maps"]:
                if size % 8:
                    continue
                seg = c["b"][fo:fo + size]
                for j in range(0, len(seg) - 7, 8):
                    if u64(seg, j) & ((1 << 48) - 1) == ptr:
                        out.append(base + j)
        return sorted(set(out))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache-dir", required=True, type=Path)
    ap.add_argument("--class-name", required=True)
    ap.add_argument("--offset", required=True, type=int)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    cs = CacheSet(a.cache_dir)
    result = {"class_name": a.class_name, "target_offset": a.offset,
              "cache_count": len(cs.caches), "class_candidates": []}
    for name_addr in cs.find_string_addrs(a.class_name):
        rec = {"name_vm": hex(name_addr), "references": []}
        for ref in cs.find_pointer_refs(name_addr):
            ro = ref - 24  # class_ro_t.name is at offset 24
            nm = cs.cstr(mask(u64(cs.read(ro + 24, 8) or b"\0" * 8)), 128) if cs.read(ro + 24, 8) else None
            if nm != a.class_name:
                continue
            raw = cs.read(ro + 48, 8)
            if raw is None:
                continue
            ivars_addr = mask(u64(raw))
            ib = cs.read(ivars_addr, 4)
            if ib is None:
                continue
            count = u32(ib, 0)
            ivars = []
            for i in range(min(count, 512)):
                e = cs.read(ivars_addr + 4 + i * 32, 32)
                if e is None:
                    break
                op = cs.read(mask(u64(e, 0)), 4)
                off = u32(op, 0) if op else None
                nm_p = cs.read(mask(u64(e, 8)), 128)
                ty_p = cs.read(mask(u64(e, 16)), 128)
                ivars.append({
                    "offset": off,
                    "name": nm_p.split(b"\0")[0].decode("utf-8", "replace") if nm_p else None,
                    "type": ty_p.split(b"\0")[0].decode("utf-8", "replace") if ty_p else None,
                    "alignment": u32(e, 24), "size": u32(e, 28),
                })
            rec["references"].append({
                "reference_vm": hex(ref), "class_ro_vm": hex(ro),
                "ivars_vm": hex(ivars_addr), "ivar_count": count,
                "ivars": ivars,
                "match": [x for x in ivars if x["offset"] == a.offset],
            })
        result["class_candidates"].append(rec)
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
