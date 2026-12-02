#!/usr/bin/env python3
"""ios27_port_check — classify M30 patch-set compatibility with a pinned XNU source.

HOST/CI-ONLY. Never touches a device.

The iOS 27 port starts from the latest public XNU source tag. This tool does the
first concrete integration step: for each patch in the M30 patch queue it records
whether the patch still applies to the new source tree, in CI application order.

Outputs a JSON report with:
  - source identity (tag/commit if available)
  - patch counts by status
  - per-patch status and first error line

Usage:
  python3 tools/ios27_port_check.py --source /path/to/xnu --patch-dir xnu/patches-minimal \
      --output report.json [--apply]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_apply(source: Path, patch: Path, check_only: bool) -> tuple[bool, str]:
    cmd = ["git", "apply"]
    if check_only:
        cmd.append("--check")
    cmd.append(str(patch))
    r = subprocess.run(cmd, cwd=source, capture_output=True, text=True)
    out = (r.stderr or r.stdout).strip().splitlines()
    return r.returncode == 0, (out[0] if out else "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, required=True, help="pinned XNU source tree")
    ap.add_argument("--patch-dir", type=Path, default=Path("xnu/patches-minimal"))
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--apply", action="store_true",
                    help="apply patches that pass --check (mutates source; CI uses a copy)")
    ap.add_argument("--xnu-tag", default="unknown")
    ap.add_argument("--xnu-sha", default="unknown")
    args = ap.parse_args()

    source = args.source.resolve()
    patch_dir = args.patch_dir.resolve()
    if not source.is_dir():
        raise SystemExit(f"source tree not found: {source}")
    patches = sorted(patch_dir.glob("*.patch"))

    results = []
    applied = 0
    for p in patches:
        ok, err = git_apply(source, p, True)
        status = "APPLIES" if ok else "NEEDS_REBASE"
        if args.apply and ok:
            ok2, err2 = git_apply(source, p, False)
            if not ok2:
                status = "APPLY_FAILED"
                err = err2
            else:
                applied += 1
        results.append({
            "patch": p.name,
            "sha256": sha256_file(p),
            "status": status,
            "detail": err,
        })

    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    report = {
        "target": "ios27-m30lte",
        "xnu_tag": args.xnu_tag,
        "xnu_sha": args.xnu_sha,
        "source": str(source),
        "patch_dir": str(patch_dir),
        "patch_count": len(patches),
        "counts": counts,
        "applied_count": applied,
        "patches": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"counts": counts, "applied": applied, "report": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
