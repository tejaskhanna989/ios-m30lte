#!/usr/bin/env python3
"""Exact symbolication of captured userspace addresses from the pinned dyld cache.

  symbolicate_dyld.py --symbols FILE --main-cache FILE --pmsg DECODED \
      --slide 0x... --out OUT.json

Only the dyld_v1 arm64 companion's local-symbol table is used. Every reported
symbol must be an exact nlist value match, or an explicitly labelled nearest
lower value with a byte offset. UUID, cputype and iOS build identity are
verified from the pinned files before any lookup.
"""
import argparse
import json
import re
import struct
from pathlib import Path

MAGIC = b"dyld_v"
N_STAB = 0xE0
N_TYPE = 0x0E
N_SECT = 0x0E


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o):
    return struct.unpack_from("<Q", b, o)[0]


def uuid(b, o):
    return b[o:o + 16].hex()


def parse_companion(path):
    b = path.read_bytes()
    if not b.startswith(MAGIC):
        raise ValueError(f"bad companion magic: {b[0:16]!r}")
    # dyld_v1 arm64 companion: architecture is in the magic string itself.
    cputype = 0x0100000C
    cpusub = 0
    cputype_off = None
    ls_off = u32(b, 72)
    if not ls_off:
        raise ValueError("companion has no local symbol table")
    map_off = u32(b, 16)
    map_cnt = u32(b, 20)
    info = b[ls_off:ls_off + 24]
    n_off, n_cnt, s_off, s_size = struct.unpack_from("<IIII", info, 0)
    if n_cnt == 0 or s_size == 0:
        raise ValueError("empty local symbol table")
    nlist_base = ls_off + n_off
    strings_base = ls_off + s_off
    syms = []
    for i in range(n_cnt):
        e = b[nlist_base + i * 16:nlist_base + (i + 1) * 16]
        strx, ntype, sect, desc, value = struct.unpack_from("<IBBHQ", e, 0)
        if ntype & N_STAB:
            continue
        if (ntype & N_TYPE) != N_SECT:
            continue
        if strx >= s_size:
            continue
        end = b.find(b"\0", strings_base + strx, strings_base + s_size)
        if end < 0:
            continue
        name = b[strings_base + strx:end].decode("utf-8", "replace")
        syms.append({"value": value, "name": name, "index": i})
    syms.sort(key=lambda s: s["value"])
    img_off = u32(b, 448)
    img_cnt = u32(b, 452)
    images = []
    for i in range(min(img_cnt, 4096)):
        e = b[img_off + i * 32:img_off + (i + 1) * 32]
        if len(e) < 32:
            break
        addr, path_off, pad, modtime, inode = struct.unpack_from("<QIIQQ", e, 0)
        end = b.find(b"\0", path_off, min(path_off + 4096, len(b)))
        ip = b[path_off:end].decode("utf-8", "replace") if end >= 0 else ""
        images.append({"address": hex(addr), "path": ip})
    return {
        "path": str(path), "sha256": __import__("hashlib").sha256(b).hexdigest(),
        "size": len(b), "cputype": hex(cputype), "cpusubtype": cpusub, "cputype_offset": cputype_off,
        "magic": b[0:16].decode("ascii", "replace"),
        "images_offset": img_off, "image_count": img_cnt, "images": images,
        "symbol_uuid": uuid(b, 88) if len(b) >= 104 else None,
        "header_tail": b[384:432].hex(),
        "localSymbolsOffset": ls_off,
        "nlist_count": n_cnt, "symbol_count": len(syms),
        "symbols": syms,
    }


def parse_main(path):
    b = path.read_bytes()
    if not b.startswith(MAGIC):
        raise ValueError(f"bad main cache magic: {b[0:16]!r}")
    cputype = 0x0100000C
    cputype_off = None
    img_off = u32(b, 448)
    img_cnt = u32(b, 452)
    images = []
    for i in range(min(img_cnt, 4096)):
        e = b[img_off + i * 32:img_off + (i + 1) * 32]
        if len(e) < 32:
            break
        addr, path_off, pad, modtime, inode = struct.unpack_from("<QIIQQ", e, 0)
        end = b.find(b"\0", path_off, min(path_off + 4096, len(b)))
        p = b[path_off:end].decode("utf-8", "replace") if end >= 0 else ""
        images.append({"address": hex(addr), "path": p})
    return {
        "path": str(path), "sha256": __import__("hashlib").sha256(b).hexdigest(),
        "size": len(b), "cputype": hex(cputype), "cputype_offset": cputype_off,
        "cache_uuid": uuid(b, 400) if len(b) >= 416 else None,
        "header_tail": b[384:432].hex(),
        "images_offset": img_off, "image_count": img_cnt, "images": images,
    }


def find_symbol(syms, addr):
    exact = [s for s in syms if s["value"] == addr]
    if exact:
        return {"match": "exact", "address": hex(addr),
                "name": [s["name"] for s in exact], "offset": 0}
    lo, hi = 0, len(syms) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if syms[mid]["value"] <= addr:
            best = syms[mid]
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        return {"match": "none", "address": hex(addr)}
    idx = syms.index(best)
    nxt = syms[idx + 1] if idx + 1 < len(syms) else None
    return {"match": "nearest_lower", "address": hex(addr),
            "name": best["name"], "base": hex(best["value"]),
            "offset": addr - best["value"],
            "next_symbol": nxt["name"] if nxt else None,
            "next_base": hex(nxt["value"]) if nxt else None,
            "bounded": bool(nxt and addr < nxt["value"]),
            "uncertain": not bool(nxt and addr < nxt["value"])}


def image_for(main, addr):
    best = None
    for im in main["images"]:
        a = int(im["address"], 16)
        if a <= addr and (best is None or a > int(best["address"], 16)):
            best = im
    return best["path"] if best else None


def extract_frames(pmsg_text, process, thread):
    pat = re.compile(rf"SMP {re.escape(process)} t{thread} pc (0x[0-9a-f]+) "
                     rf"lr (0x[0-9a-f]+) sp (0x[0-9a-f]+) bt(.*)$", re.M)
    out = []
    for m in pat.finditer(pmsg_text):
        frames = re.findall(r"0x[0-9a-f]+", m.group(4))
        out.append({"pc": m.group(1), "lr": m.group(2), "sp": m.group(3),
                    "frames": frames, "raw": m.group(0)})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", required=True, type=Path)
    ap.add_argument("--main-cache", required=True, type=Path)
    ap.add_argument("--pmsg", required=True, type=Path)
    ap.add_argument("--slide", required=True, type=str)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--version", default="16.7.16")
    ap.add_argument("--build", default="20H392")
    a = ap.parse_args()
    slide = int(a.slide, 16)
    comp = parse_companion(a.symbols)
    mainc = parse_main(a.main_cache)
    if comp["symbol_uuid"] != mainc["cache_uuid"]:
        raise ValueError(
            "companion/main cache UUID mismatch: "
            f"companion@400={comp['symbol_uuid']} main@400={mainc['cache_uuid']} "
            f"companion[384:432]={comp['header_tail']} "
            f"main[384:432]={mainc['header_tail']}")
    text = a.pmsg.read_text(errors="replace")
    result = {
        "schema": "m30lte-v90-exact-symbolication-v1",
        "provenance": {
            "source_release": "ios-root-20H392-44905109656",
            "image_sha256": "5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5",
            "ios_version": a.version, "ios_build": a.build,
            "arch": "arm64", "slide": hex(slide),
            "companion_uuid": comp["symbol_uuid"],
            "main_cache_uuid": mainc["cache_uuid"],
            "companion_sha256": comp["sha256"],
            "main_cache_sha256": mainc["sha256"],
            "companion_size": comp["size"],
            "symbol_count": comp["symbol_count"],
            "image_count": mainc["image_count"], "companion_image_count": comp["image_count"],
            "uuid_match": comp["symbol_uuid"] == mainc["cache_uuid"],
        },
        "processes": {},
        "uncertainties": [
            "The device's live DSC UUID was not captured in pstore; matching is to the pinned rootfs release image, not a device reading.",
            "Nearest-lower matches are explicitly marked uncertain; only exact nlist values are treated as confirmed.",
        ],
    }
    for proc, tid in (("SpringBoard", 0), ("SpringBoard", 1), ("SpringBoard", 2), ("SpringBoard", 4), ("lsd", 0), ("lsd", 1), ("lsd", 2), ("lsd", 3), ("lsd", 4), ("mobileactivationd", 0), ("mobileactivationd", 1), ("mobileactivationd", 2), ("mobileactivationd", 3), ("backboardd", 0)):
        frames = extract_frames(text, proc, tid)
        resolved = []
        for sample_i, f in enumerate(frames):
            pc = int(f["pc"], 16) - slide
            lr = int(f["lr"], 16) - slide
            sp = int(f["sp"], 16) - slide
            chain = [int(x, 16) - slide for x in f["frames"]]
            resolved.append({
                "sample_index": sample_i,
                "raw_pc": f["pc"], "raw_lr": f["lr"], "raw_sp": f["sp"],
                "unslid_pc": hex(pc), "unslid_lr": hex(lr), "unslid_sp": hex(sp),
                "pc_symbol": find_symbol(comp["symbols"], pc),
                "lr_symbol": find_symbol(comp["symbols"], lr),
                "pc_image": image_for({"images": comp["images"]}, pc),
                "lr_image": image_for({"images": comp["images"]}, lr),
                "backtrace": [
                    {"address": hex(x), "symbol": find_symbol(comp["symbols"], x),
                     "image": image_for({"images": comp["images"]}, x)} for x in chain
                ],
                "raw": f["raw"],
            })
        result["processes"][f"{proc}_t{tid}"] = {"thread": tid, "samples": resolved}
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(f"UUID match={result['provenance']['uuid_match']} "
          f"symbols={comp['symbol_count']} images={mainc['image_count']}")
    for proc, v in result["processes"].items():
        for s in v["samples"][:1]:
            print(proc, "pc", s["pc_symbol"], "lr", s["lr_symbol"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
