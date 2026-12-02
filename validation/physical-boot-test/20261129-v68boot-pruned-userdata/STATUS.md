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

## Final result (device returned to TWRP by operator)

User observation: STILL APPLE LOGO (no SpringBoard UI, no lockscreen).
Pstore pulled read-only after return to recovery:
- 16,372 bytes, SHA 8302e5e3803450f1ee41789e80078519c0a766c50b08880fcc87ed12c0de4154
- 161 records / 160 XNU, clean=False (ring wrapped at head), NO 0457 FBT records
  (v68 kernel has no logger) and no FBT budget truncation.
- FB reached v=33000 sw=8 pr=6 copied=60,652,800 (6 presents; 4 survived in
  ring), all heartbeats dirty=0, then idle. This is 2 presents short of the
  accepted v68 boot (8 presents / 70,761,600).
- ZERO SpringBoard / SBERR / FrontBoard / NSException / CRASH / SMP / lsd /
  containermanagerd records; 24 securityd sel 10 rejections, 26 SWEET AKS.
  IRT line is pre-patch state=2 (patch line rotated out, as in original v68).

Conclusion: accepted v68 BOOT + pruned USERDATA did NOT produce a visible
native lockscreen. No lockscreen success claimed. BOOT-only was written;
USERDATA/SYSTEM/RECOVERY untouched; original BOOT backup still 469c12d2...;
no further flash or reboot performed by harness.
