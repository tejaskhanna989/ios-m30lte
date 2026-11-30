#!/usr/bin/env python3
"""Read-only dyld shared-cache forensics for the pinned iOS rootfs.

  dyld_cache_forensics.py --symbols FILE --cache-dir DIR --label NAME \
      --names NAME... --out OUT.json

Parses every cache file in DIR, the companion local-symbol table, then maps
each requested symbol to its VM address, file offset, page boundary and exact
bytes. No device access, no writes to the cache files.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

PAGE = 0x4000


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def load_symbols(path):
    b = Path(path).read_bytes()
    if not b.startswith(b"dyld_v"):
        raise ValueError("not a dyld symbols file")
    ls = u32(b, 72)
    if not ls:
        raise ValueError("no local symbols table")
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
    return b, ls + n_off, n_cnt, ls + s_off, s_size, syms


def find_symbol(sym, wanted):
    b, nb, cnt, st, ssize, syms = sym
    exact, fuzzy = [], []
    wb = wanted.encode()
    for i in range(cnt):
        strx, ntype, sect, desc, value = struct.unpack_from("<IBBHQ", b, nb + i * 16)
        if strx >= ssize:
            continue
        end = b.find(b"\0", st + strx, st + ssize)
        if end < 0:
            continue
        name = b[st + strx:end].decode("utf-8", "replace")
        if name == wanted:
            exact.append((value, name, i))
        elif wb in name.encode("utf-8", "replace"):
            fuzzy.append((value, name, i))
        if len(exact) >= 8:
            break
    return exact or fuzzy[:8]


def parse_cache(path):
    b = Path(path).read_bytes()
    if not b.startswith(b"dyld_v"):
        return None
    mo, mc = u32(b, 16), u32(b, 20)
    if not mo or mc > 4096:
        return None
    mappings = []
    for i in range(mc):
        o = mo + i * 32
        if o + 32 > len(b):
            break
        addr, size, fileoff = struct.unpack_from("<QQQ", b, o)
        maxp, initp = struct.unpack_from("<II", b, o + 24)
        mappings.append({
            "vmaddr": hex(addr), "vmsize": hex(size),
            "fileoff": hex(fileoff), "maxProt": maxp, "initProt": initp,
        })
    return {
        "path": str(path), "size": len(b),
        "sha256": hashlib.sha256(b).hexdigest(),
        "magic": b[:16].decode("latin1"),
        "mappingOffset": hex(mo), "mappingCount": mc,
        "mappings": mappings, "_bytes": b,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", required=True, type=Path)
    ap.add_argument("--cache-dir", required=True, type=Path)
    ap.add_argument("--label", required=True)
    ap.add_argument("--names", required=True, nargs="+")
    ap.add_argument("--uuid-seed", help="hex UUID to locate in cache headers")
    ap.add_argument("--addresses", nargs="*", default=[],
                    help="hex VM addresses to dump raw byte windows for")
    ap.add_argument("--window", type=int, default=4096,
                    help="bytes per address window (default 4096)")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()

    sym = load_symbols(a.symbols)
    caches = []
    for p in sorted(a.cache_dir.glob("dyld_shared_cache_arm64*")):
        if p.name.endswith(".symbols"):
            continue
        c = parse_cache(p)
        if c:
            caches.append(c)
    result = {
        "label": a.label,
        "cache_dir": str(a.cache_dir),
        "symbols_sha256": hashlib.sha256(Path(a.symbols).read_bytes()).hexdigest(),
        "caches": [{k: v for k, v in c.items() if k != "_bytes"} for c in caches],
        "functions": {},
    }
    for name in a.names:
        hits = find_symbol(sym, name)
        entries = []
        for value, found_name, idx in hits:
            located = None
            for c in caches:
                for m in c["mappings"]:
                    addr = int(m["vmaddr"], 16)
                    size = int(m["vmsize"], 16)
                    if addr <= value < addr + size:
                        fo = int(m["fileoff"], 16) + (value - addr)
                        cb = c["_bytes"]
                        if fo + PAGE > len(cb):
                            continue
                        page = int(m["fileoff"], 16) + ((value - addr) // PAGE) * PAGE
                        within = (value - addr) % PAGE
                        located = {
                            "cache": Path(c["path"]).name,
                            "cache_sha256": c["sha256"],
                            "vmaddr": hex(value),
                            "file_offset": hex(fo),
                            "page_file_offset": hex(page),
                            "offset_in_page": hex(within),
                            "maxProt": m["maxProt"], "initProt": m["initProt"],
                            "bytes_64": cb[fo:fo + 64].hex(),
                            "page_first_32": cb[page:page + 32].hex(),
                            "bytes_at_within_16": cb[page + within:page + within + 16].hex(),
                        }
                        break
                if located:
                    break
            entries.append({"name": found_name, "nlist_index": idx, "located": located})
        result["functions"][name] = entries

    result["address_windows"] = []
    for ahex in a.addresses:
        addr = int(ahex, 16)
        for c in caches:
            for m in c["mappings"]:
                base = int(m["vmaddr"], 16)
                size = int(m["vmsize"], 16)
                if not (base <= addr < base + size):
                    continue
                fo = int(m["fileoff"], 16) + (addr - base)
                cb = c["_bytes"]
                w = min(a.window, len(cb) - fo)
                if w <= 0:
                    continue
                lower = [x for x in sym[5] if x[0] <= addr]
                sym_base, sym_name = lower[-1] if lower else (None, None)
                exact = [n for v, n in sym[5] if v == addr]
                result["address_windows"].append({
                    "vmaddr": hex(addr), "cache": Path(c["path"]).name,
                    "exact_symbols": exact[:16],
                    "nearest_symbol": sym_name,
                    "nearest_symbol_base": hex(sym_base) if sym_base is not None else None,
                    "offset_in_symbol": (addr - sym_base) if sym_base is not None else None,
                    "cache_sha256": c["sha256"], "file_offset": hex(fo),
                    "window_bytes": w, "initProt": m["initProt"],
                    "maxProt": m["maxProt"], "bytes": cb[fo:fo + w].hex(),
                })
                break
            else:
                continue
            break

    if a.uuid_seed:
        seed = bytes.fromhex(a.uuid_seed)
        for c in caches:
            pos = c["_bytes"].find(seed)
            c2 = next(x for x in result["caches"] if x["path"] == c["path"])
            c2["uuid_offset"] = hex(pos) if pos >= 0 else None

    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"{a.label}: caches={len(caches)} functions={len(result['functions'])}")
    for name, entries in result["functions"].items():
        loc = entries[0]["located"] if entries else None
        print(name, "->", (loc or {}).get("cache"), (loc or {}).get("file_offset"))


if __name__ == "__main__":
    main()
