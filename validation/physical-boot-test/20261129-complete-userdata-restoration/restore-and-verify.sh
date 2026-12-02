#!/bin/bash
# AUTHORIZED no-backup restoration of complete original v68 USERDATA image.
# USERDATA p28 ONLY. No Heimdall, no Fastboot, no other partition, no reboot.
set -euo pipefail

IMG=/home/tejas/Downloads/complete-userdata/ios-root-20H392.img
EXPECT=5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5
SIZE=21474836480
USERDATA_SIZE=57038340096
BOOT_PREFIX_EXPECT=629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50
D=/home/tejas/opencode-work/v87work/validation/physical-boot-test/20261129-complete-userdata-restoration
LOG="$D/run.log"
mkdir -p "$D"
exec >"$LOG" 2>&1

[ "${M30_USERDATA_RESTORE_NOBACKUP:-0}" = "1" ] || { echo "STOP: no-backup restore not authorized"; exit 1; }
echo "=== no-backup USERDATA restore $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

echo "source image gate"
[ -f "$IMG" ] || { echo "STOP: image missing"; exit 1; }
GOT_SIZE=$(stat -c %s "$IMG")
[ "$GOT_SIZE" = "$SIZE" ] || { echo "STOP: image size $GOT_SIZE"; exit 1; }
GOT=$(sha256sum "$IMG" | awk '{print $1}')
[ "$GOT" = "$EXPECT" ] || { echo "STOP: image SHA $GOT"; exit 1; }
echo "image_size=$GOT_SIZE image_sha=$GOT"

echo "device preflight"
[ "$(adb get-state 2>/dev/null || echo unknown)" = "recovery" ] || { echo "STOP: not in recovery"; exit 1; }
adb shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.bootloader; getprop ro.serialno'
[ "$(adb shell getprop ro.product.device | tr -d '\r')" = "m30lte" ] || { echo "STOP: wrong device"; exit 1; }
[ "$(adb shell getprop ro.bootloader | tr -d '\r')" = "M305FDDU8CVK1" ] || { echo "STOP: wrong bootloader"; exit 1; }
MAP=$(adb shell readlink -f /dev/block/by-name/USERDATA | tr -d '\r')
CAP=$(adb shell blockdev --getsize64 /dev/block/by-name/USERDATA | tr -d '\r')
echo "userdata_map=$MAP capacity=$CAP"
[ "$MAP" = "/dev/block/mmcblk0p28" ] || { echo "STOP: wrong USERDATA mapping"; exit 1; }
[ "$CAP" = "$USERDATA_SIZE" ] || { echo "STOP: wrong USERDATA capacity"; exit 1; }
[ "$SIZE" -lt "$CAP" ] || { echo "STOP: image does not fit"; exit 1; }
BP=$(adb exec-out 'dd if=/dev/block/by-name/BOOT bs=2048 count=7966 2>/dev/null' | sha256sum | awk '{print $1}')
[ "$BP" = "$BOOT_PREFIX_EXPECT" ] || { echo "STOP: BOOT prefix $BP"; exit 1; }
echo "boot_prefix=$BP"

echo "writing USERDATA p28 only via TWRP dd $(date -u +%Y-%m-%dT%H:%M:%SZ)"
cat "$IMG" | adb shell 'dd of=/dev/block/by-name/USERDATA bs=4M' \
  > "$D/dd-stdout.txt" 2> "$D/dd-stderr.txt"
cat "$D/dd-stderr.txt"
adb shell sync || true
echo "dd complete $(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo "readback verification"
adb exec-out 'dd if=/dev/block/by-name/USERDATA bs=4M count=5120 2>/dev/null' \
  | sha256sum > "$D/readback.sha256"
RB=$(awk '{print $1}' "$D/readback.sha256")
echo "readback_sha=$RB"
[ "$RB" = "$EXPECT" ] || { echo "STOP: readback SHA mismatch"; exit 1; }

echo "HFSX signature"
adb shell 'dd if=/dev/block/by-name/USERDATA bs=1 skip=1024 count=4 2>/dev/null | od -x' \
  > "$D/hfsx-signature.txt" 2>&1
cat "$D/hfsx-signature.txt"
grep -qi '5848' "$D/hfsx-signature.txt" || { echo "STOP: HFSX signature invalid"; exit 1; }

echo "filesystem health"
if adb shell 'command -v fsck.hfsplus' >/dev/null 2>&1; then
  adb shell 'fsck.hfsplus -n /dev/block/by-name/USERDATA' > "$D/fsck.txt" 2>&1 || true
  cat "$D/fsck.txt"
else
  echo "fsck.hfsplus unavailable in recovery; integrity established by full readback SHA + HFSX signature"
fi

echo "BOOT unchanged after write"
BP2=$(adb exec-out 'dd if=/dev/block/by-name/BOOT bs=2048 count=7966 2>/dev/null' | sha256sum | awk '{print $1}')
echo "boot_prefix_after=$BP2"
[ "$BP2" = "$BOOT_PREFIX_EXPECT" ] || { echo "STOP: BOOT changed"; exit 1; }

echo "VERIFICATION PASS $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "NO REBOOT ISSUED — awaiting operator instruction"
