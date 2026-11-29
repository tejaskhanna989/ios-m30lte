# v68 BOOT test — authorized run status (2026-11-29)

Authorized BOOT-only flash executed:
- Device preflight PASS: m30lte / M305FDDU8CVK1 / 320081735bb166a3, recovery.
- BOOT partition /dev/block/mmcblk0p12, 33,554,432 bytes.
- Original BOOT backup verified 469c12d2...441e78 (not touched).
- Image verified 629843b5...8c50, 16,314,368 bytes.
- `heimdall flash --BOOT ... --no-reboot`: "BOOT upload successful".
- Only BOOT was flashed. No USERDATA/SYSTEM/RECOVERY write, no fastboot.

STOP condition: after `heimdall print-pit --resume` the device did not return
to recovery, so the scripted BOOT readback (7966 sectors) could not be
performed. No second reboot was issued by the harness. Device is currently
not visible to ADB and not in download mode — it booted from the new BOOT.

Next operator action: observe the physical screen for at most 10 minutes for
genuine SpringBoard-driven iOS UI, then return the device to TWRP. No further
flash or reboot by the harness. Once in TWRP, pull pstore read-only; the v68
kernel has no 0457 logger, so the full 16 KB ring is available.

run.log preserves the full flash/PIT evidence.
