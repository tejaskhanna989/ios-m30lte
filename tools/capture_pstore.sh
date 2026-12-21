#!/usr/bin/env bash
# Pull the pstore console ring from a TWRP session and summarize the sampler.
# Usage: tools/capture_pstore.sh [OUTDIR] [SERIAL]
# Read-only: pulls /sys/fs/pstore/pmsg-ramoops-0, verifies the on-device hash
# matches the pulled bytes, decodes it and prints every SMP line plus the
# sampler timeline (stuck/looping detection).
#
# v68: never decode a missing/empty pull. If TWRP exposes no pmsg file (seen in
# v67: pstore mounted but empty), preserve whatever IS available (listing,
# dmesg ramoops lines) into OUTDIR, keep the exit status non-zero and do NOT
# write a bogus/empty raw capture over an existing one.
set -uo pipefail
OUT=${1:-/tmp/opencode/capture}
SERIAL=${2:-320081735bb166a3}
ADB="adb -s $SERIAL"
PSTORE=/sys/fs/pstore/pmsg-ramoops-0
mkdir -p "$OUT"

$ADB get-state >/dev/null 2>&1 || { echo "ERROR: no adb device $SERIAL" >&2; exit 2; }

# Preserve the pstore directory state and ramoops dmesg lines either way.
$ADB shell "ls -la /sys/fs/pstore/ 2>&1" > "$OUT/pstore-listing.txt" || true
$ADB shell "dmesg 2>/dev/null | grep -iE 'ramoops|pstore' | tail -20" > "$OUT/ramoops-dmesg.txt" || true

if ! $ADB shell "[ -s $PSTORE ]" ; then
    echo "ERROR: $PSTORE missing or empty on device (pstore zone not exposed)" >&2
    echo "  preserved: $OUT/pstore-listing.txt $OUT/ramoops-dmesg.txt" >&2
    exit 3
fi

WANT=$($ADB shell "sha256sum $PSTORE" | awk '{print $1}')
RAW="$OUT/pmsg-ramoops-0.raw"
$ADB pull "$PSTORE" "$RAW" >/dev/null
GOT=$(sha256sum "$RAW" | awk '{print $1}')
echo "on-device $WANT"
echo "pulled    $GOT"
if [ "$WANT" != "$GOT" ]; then
    echo "ERROR: pulled capture does not match on-device hash; keeping raw for inspection, not decoding" >&2
    exit 4
fi

python3 tools/decode_pmsg.py "$RAW" -o "$OUT/decoded.txt" >/dev/null
echo "== SMP records =="
grep -a "SMP" "$OUT/decoded.txt" || echo "(no SMP records)"
echo "== CRASH/STR attribution =="
grep -aE "CRASH|STR scan of|STR done" "$OUT/decoded.txt" || echo "(no CRASH/STR records in retained window)"
echo "== timeline =="
python3 tools/sampler_timeline.py "$OUT/decoded.txt"
