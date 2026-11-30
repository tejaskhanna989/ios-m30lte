#!/usr/bin/env python3
"""Exact symbolication of arbitrary raw crash addresses from the pinned cache.

Uses only symbolicate_dyld.py's verified companion/main-cache parsers and its
exact-or-nearest-lower symbol lookup. No device access.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from symbolicate_dyld import parse_companion, parse_main, find_symbol, image_for


def resolve(comp, mainc, syms, slide, raw):
    addr = int(raw, 16)
    unslid = addr - slide
    hit = find_symbol(syms, unslid)
    hit["raw"] = raw
    hit["unslid"] = hex(unslid)
    hit["image"] = image_for(mainc, unslid)
    return hit


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", required=True, type=Path)
    ap.add_argument("--main-cache", required=True, type=Path)
    ap.add_argument("--targets", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    t = json.loads(a.targets.read_text())
    comp = parse_companion(a.symbols)
    mainc = parse_main(a.main_cache)
    if comp["symbol_uuid"] != mainc["cache_uuid"]:
        raise ValueError("UUID mismatch")
    if comp["symbol_uuid"] != t["expected_uuid"]:
        raise ValueError("companion UUID mismatch")
    if comp["sha256"] != t["expected_companion_sha256"]:
        raise ValueError("companion hash mismatch")
    if mainc["sha256"] != t["expected_main_cache_sha256"]:
        raise ValueError("main cache hash mismatch")
    slide = int(t["slide"], 16)
    syms = comp["symbols"]
    result = {
        "schema": "m30lte-v104-exact-crash-symbolication-v1",
        "provenance": {
            "source_release": "ios-root-20H392-44905109656",
            "slide": hex(slide),
            "companion_uuid": comp["symbol_uuid"],
            "main_cache_uuid": mainc["cache_uuid"],
            "companion_sha256": comp["sha256"],
            "main_cache_sha256": mainc["sha256"],
            "companion_size": comp["size"],
            "symbol_count": comp["symbol_count"],
            "image_count": mainc["image_count"],
            "uuid_match": True,
            "hash_match": True,
        },
        "target_file_sha256": hashlib.sha256(a.targets.read_bytes()).hexdigest(),
        "tool_sha256": {
            "symbolicate_dyld.py": hashlib.sha256((Path(__file__).resolve().parent / "symbolicate_dyld.py").read_bytes()).hexdigest(),
            "symbolicate_crash_addresses.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "processes": {},
    }
    for target in t["targets"]:
        entry = {k: target[k] for k in ("name", "record", "mh", "pc", "lr", "sp", "fp", "far", "bt")}
        entry["pc_resolved"] = resolve(comp, mainc, syms, slide, target["pc"])
        entry["lr_resolved"] = resolve(comp, mainc, syms, slide, target["lr"])
        entry["bt_resolved"] = [resolve(comp, mainc, syms, slide, x) for x in target["bt"]]
        result["processes"][target["name"]] = entry
    a.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    for name, e in result["processes"].items():
        print("===", name, "===")
        for key in ("pc_resolved", "lr_resolved"):
            r = e[key]
            print(key, r.get("raw"), "->", r.get("match"), r.get("name"), r.get("offset"), r.get("image"))
        for i, r in enumerate(e["bt_resolved"]):
            print(" bt", i, r.get("raw"), "->", r.get("match"), r.get("name"), r.get("offset"), r.get("image"))


if __name__ == "__main__":
    main()
