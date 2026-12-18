#!/usr/bin/env bash
# Pull the pstore console ring from a TWRP session and summarize the sampler.
# Usage: tools/capture_pstore.sh [OUTDIR]
# Read-only: pulls /sys/fs/pstore/pmsg-ramoops-0, decodes it and prints every
# SMP line plus the sampler timeline (stuck/looping detection).
set -euo pipefail
OUT=${1:-/tmp/opencode/capture}
mkdir -p "$OUT"
adb get-state >/dev/null   # TWRP is 'recovery'; adb wait-for-device would hang
adb pull /sys/fs/pstore/pmsg-ramoops-0 "$OUT/pmsg-ramoops-0.raw"
sha256sum "$OUT/pmsg-ramoops-0.raw"
python3 tools/decode_pmsg.py "$OUT/pmsg-ramoops-0.raw" -o "$OUT/decoded.txt" >/dev/null
echo "== SMP records =="
grep -a "SMP" "$OUT/decoded.txt" || echo "(no SMP records)"
echo "== timeline =="
python3 tools/sampler_timeline.py "$OUT/decoded.txt"
