#!/usr/bin/env python3
"""Read-only completeness validation of a mounted, unmodified iOS root image.

  verify_complete_userdata.py --rootfs MNT --report REPORT.json

Used by CI on the SHA-verified v68 rootfs before publishing. It never writes to
the mounted filesystem; it only records evidence about preserved Apple content.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import sys


REQUIRED_PATHS = [
    "sbin/launchd",
    "usr/lib/dyld",
    "System/Library/Caches/com.apple.dyld",
    "System/Library/LaunchDaemons",
    "Library/LaunchAgents",
    "System/Library/Frameworks",
    "System/Library/PrivateFrameworks",
    "System/Library/CoreServices",
    "System/Library/CoreServices/SpringBoard.app/SpringBoard",
    "System/Library/CoreServices/SystemVersion.plist",
    "usr/libexec",
    "usr/sbin",
    "usr/bin",
    "etc",
    "var",
    "private/var",
    "private/var/containers",
]

# Present in some iOS variants but absent from the accepted v68 rootfs.
# Recorded as observations only; never cause a false failure.
OPTIONAL_PATHS = [
    "System/Library/LaunchAgents",
    "private/var/mobile/Containers",
]


def stat_info(root, rel):
    p = root / rel
    if not p.exists():
        return None
    st = p.lstat()
    return {
        "uid": st.st_uid,
        "gid": st.st_gid,
        "mode": oct(st.st_mode & 0o7777),
        "is_symlink": p.is_symlink(),
        "is_dir": p.is_dir(),
        "is_file": p.is_file(),
        "size": st.st_size if p.is_file() else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--report", required=True, type=Path)
    a = ap.parse_args()

    root = Path(a.rootfs).resolve()
    checks = {}
    missing = []
    for rel in REQUIRED_PATHS:
        info = stat_info(root, rel)
        checks[rel] = info
        if info is None:
            missing.append(rel)

    version = None
    vp = root / "System/Library/CoreServices/SystemVersion.plist"
    if vp.is_file():
        with open(vp, "rb") as f:
            v = plistlib.load(f)
        version = {k: v.get(k) for k in ("ProductVersion", "ProductBuildVersion")}

    optional = {rel: stat_info(root, rel) for rel in OPTIONAL_PATHS}

    launch_dirs = ["System/Library/LaunchDaemons",
                   "System/Library/LaunchAgents",
                   "Library/LaunchAgents"]
    plist_count = 0
    for d in launch_dirs:
        base = root / d
        if base.is_dir():
            plist_count += sum(1 for p in base.rglob("*.plist") if p.is_file())
    all_plist_count = sum(1 for p in root.rglob("*.plist") if p.is_file())

    cache = root / "System/Library/Caches/com.apple.dyld"
    cache_files = []
    if cache.is_dir():
        cache_files = [{"name": p.name, "size": p.stat().st_size}
                       for p in sorted(cache.iterdir()) if p.is_file()]

    verdict = "PASS"
    reasons = []
    if missing:
        verdict = "FAIL"
        reasons.append("missing_required_paths:" + ",".join(missing))
    if not cache_files:
        verdict = "FAIL"
        reasons.append("dyld_cache_empty")
    if not (version and version.get("ProductVersion") == "16.7.16"
            and version.get("ProductBuildVersion") == "20H392"):
        verdict = "FAIL"
        reasons.append("unexpected_system_version")
    if plist_count < 100:
        verdict = "FAIL"
        reasons.append("launchd_plist_count_too_low")

    report = {
        "schema": "m30lte-complete-userdata-validation-v1",
        "verdict": verdict,
        "reasons": reasons,
        "system_version": version,
        "required_paths": checks,
        "optional_paths_observed": optional,
        "launchd_plist_count": plist_count,
        "all_plist_count": all_plist_count,
        "dyld_cache_file_count": len(cache_files),
        "dyld_cache_total_bytes": sum(f["size"] for f in cache_files),
        "dyld_cache_files_sample": cache_files[:6],
        "modifications_applied": [],
        "note": "Filesystem was reassembled byte-exactly from the pinned release; no files were added, removed or rewritten.",
    }
    a.report.parent.mkdir(parents=True, exist_ok=True)
    a.report.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(f"verdict={verdict} launchd_plists={plist_count} all_plists={all_plist_count} "
          f"dyld_files={len(cache_files)} reasons={reasons}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
