#!/bin/sh
# ONE authorization-gated BOOT-only test: accepted v68 BOOT + currently flashed pruned USERDATA.
# Requires explicit operator approval via M30_BOOT_FLASH_APPROVED=1.
# No USERDATA/SYSTEM/RECOVERY write. No fastboot. No six-hour wait.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
BOOT="$ROOT/validation/ios-candidate-v68-out/ios-boot.img"
EXPECT=629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50
BACKUP=/home/tejas/Projects/m30lte-ios/m30-boot-original/boot.img
BACKUP_SHA=469c12d2d304ff4b2f07ea89ff1bc329a77f8f73037420aa260c9e68db441e78
SECTORS=7966
LOG="$ROOT/validation/physical-boot-test/20261129-v68boot-pruned-userdata/run.log"
exec >"$LOG" 2>&1

[ "${M30_BOOT_FLASH_APPROVED:-0}" = "1" ] || { echo "STOP: BOOT flash not authorized"; exit 1; }
echo "=== v68 BOOT test started $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

echo "verifying BOOT image"
GOT=$(sha256sum "$BOOT" | awk '{print $1}')
[ "$GOT" = "$EXPECT" ] || { echo "STOP: BOOT image hash mismatch"; exit 1; }
echo "boot_image_sha=$GOT size=$(stat -c %s "$BOOT")"

echo "verifying original BOOT backup"
GB=$(sha256sum "$BACKUP" | awk '{print $1}')
[ "$GB" = "$BACKUP_SHA" ] || { echo "STOP: BOOT backup mismatch"; exit 1; }

echo "device preflight"
[ "$(adb get-state 2>/dev/null || echo unknown)" = "recovery" ] || { echo "STOP: device not in recovery"; exit 1; }
adb shell 'getprop ro.product.device; getprop ro.bootloader; getprop ro.serialno'
readlink_out=$(adb shell readlink -f /dev/block/by-name/BOOT | tr -d '\r')
size=$(adb shell blockdev --getsize64 /dev/block/by-name/BOOT | tr -d '\r')
echo "boot_partition=$readlink_out size=$size"
[ "$size" = "33554432" ] || { echo "STOP: unexpected BOOT partition size"; exit 1; }

echo "entering download mode"
adb reboot download
sleep 15
heimdall detect
heimdall flash --BOOT "$BOOT" --no-reboot

echo "resuming to recovery for BOOT readback"
heimdall print-pit --resume || true
for i in $(seq 1 60); do
  [ "$(adb get-state 2>/dev/null || echo unknown)" = "recovery" ] && break
  sleep 5
done
[ "$(adb get-state 2>/dev/null || echo unknown)" = "recovery" ] || { echo "STOP: recovery not back"; exit 1; }
adb exec-out dd if=/dev/block/by-name/BOOT bs=2048 count=$SECTORS 2>/dev/null \
  | sha256sum > "$ROOT/validation/physical-boot-test/20261129-v68boot-pruned-userdata/readback.sha256"
RB=$(awk '{print $1}' "$ROOT/validation/physical-boot-test/20261129-v68boot-pruned-userdata/readback.sha256")
echo "readback_sha=$RB"
[ "$RB" = "$EXPECT" ] || { echo "STOP: BOOT readback mismatch"; exit 1; }

echo "READBACK PASS — booting once $(date -u +%Y-%m-%dT%H:%M:%SZ)"
adb reboot
echo "OBSERVE PHYSICAL SCREEN FOR AT MOST 10 MINUTES."
echo "Milestone: genuine iOS UI beyond Apple logo (lockscreen preferred)."
echo "If still Apple logo at +10 min, return to TWRP and pull pstore (v68 kernel has full ring)."
