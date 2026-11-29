# Read-only recovery assessment (2026-11-29)

No flash, format, erase, repartition, resume, reboot, Smart Switch or other
physical action was performed for this assessment.

## Device state
- Heimdall: `Device detected` (also with `--verbose`); device is in Samsung
  USB Download mode.
- USB descriptors: VID/PID `04e8:685d`, manufacturer SAMSUNG, product
  "Gadget Serial"; `iSerial` is empty. USB Download mode does not expose the
  device serial, so exact identity cannot be re-confirmed in this mode. The
  last confirmed identity, immediately before the write attempt, was the
  authorized Galaxy M30 (`m30lte`, bootloader `M305FDDU8CVK1`) in recovery.
- ADB: no device; recovery is not currently reachable over ADB.

## PIT inspection (read-only)
`heimdall download-pit --output <host file> --no-reboot` succeeded; the
device remained in Download mode. PIT is 8,192 bytes, host SHA-256
`30e4b880e3bf9b665c8c456e10f74efb115ebb1c9d8b25394ea3f710daf5f022`.
Printed from the host file only (`heimdall print-pit --file`).

| partition | PIT entry | identifier | block offset | block count |
|---|---|---|---|---|
| BOOT | #15 | 12 | 153600 | 65536 (33,554,432 B) |
| RECOVERY | #16 | 13 | 219136 | 77824 (39,845,888 B) |
| SYSTEM | #23 | 20 | 442368 | 7,798,784 |
| USERDATA | #31 | 28 | 10729472 | 0 (dynamic; blockdev measured 57,038,340,096 B before the attempt) |

PIT structure and all four mappings are intact; no repartition occurred.

## Heimdall failure evidence
Preserved in `run.log` and `STATUS.md`: `heimdall flash --USERDATA <20 GiB>`
failed at `0%` with `Failed to confirm end of file transfer sequence`,
`USERDATA upload failed`, and `Failed to send end session packet`.

## Was USERDATA partially written?
There is no evidence of any completed sector transfer: Heimdall never moved
past 0% and never confirmed end-of-transfer. A partial write cannot be
definitively excluded without reading the partition, which the operator has
forbidden. No format/erase was issued. The safest assumption is "unknown but
no confirmed write"; do not treat USERDATA as verified.

## Safest recovery route (NOT performed)
- RECOVERY is still mapped in the PIT. The non-flash way out of Download Mode
  is the established `heimdall print-pit --resume` (or `close-pc-screen
  --resume`); this reboots the device and is a physical action requiring
  explicit approval. It may boot the currently flashed BOOT image (the v68
  candidate from the prior authorized BOOT test) rather than TWRP; if it does
  not enter TWRP, use the hardware recovery key combination.
- Do NOT use Smart Switch / emergency software recovery: it can rewrite
  BOOT/RECOVERY/USERDATA and would jeopardize the preserved artifacts.
- Original BOOT backup remains intact at SHA-256 `469c12d2...441e78`.
