#!/usr/bin/env bash
# Pull the persistent console log (0047) from USERDATA read-only via TWRP.
# Usage: tools/sweet-log-pull.sh [OUT.bin]   (adb device must be in recovery)
set -euo pipefail
OUT="${1:-/tmp/opencode/sweetlog-region.bin}"
PART=/dev/block/by-name/USERDATA
SIZE_BYTES=$((4 * 1024 * 1024 + 512))
adb wait-for-device
SIZE=$(adb shell "blockdev --getsize64 $PART" | tr -d '\r')
echo "USERDATA size: $SIZE bytes"
SKIP=$(((SIZE - SIZE_BYTES) / 512))
COUNT=$((SIZE_BYTES / 512))
adb shell "dd if=$PART of=/tmp/sweetlog-region.bin bs=512 skip=$SKIP count=$COUNT 2>/dev/null"
adb pull /tmp/sweetlog-region.bin "$OUT"
adb shell "rm -f /tmp/sweetlog-region.bin"
echo "region saved to $OUT"
