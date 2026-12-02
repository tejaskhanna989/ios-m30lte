# v102 — v68 + pristine USERDATA reproduction: verified artifacts, execution blocked

No device write, flash, reboot or partition modification was performed. No kernel
patch or new candidate exists. `main` only.

## 1. Verified artifacts (host, full hashes)

| artifact | path | size | SHA-256 |
|---|---|---|---|
| accepted v68 BOOT | `validation/ios-candidate-v68-out/ios-boot.img` | 16,314,368 B | `629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50` — MATCH |
| original BOOT backup | `/home/tejas/Projects/m30lte-ios/m30-boot-original/boot.img` | 33,554,432 B | `469c12d2d304ff4b2f07ea89ff1bc329a77f8f73037420aa260c9e68db441e78` — MATCH |
| pristine complete USERDATA | `/home/tejas/opencode-work/userdata-restore/ios-root-20H392.img` | 21,474,836,480 B | `5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5` — MATCH |

The original `/home/tejas/Downloads/complete-userdata/ios-root-20H392.img` no longer
exists. It was reconstructed from release `ios-root-20H392-44905109656`; all four
parts passed `sha256sum -c parts-sha256.txt`, and the reconstructed image full hash
matches exactly. BOOT p12 capacity 33,554,432 B; USERDATA p28 capacity
57,038,340,096 B — image fits.

## 2. Device state — hard blocker

Read-only checks:
- `adb devices -l` -> no devices.
- `heimdall detect` -> no compatible download-mode device.
- `lsusb` -> no Samsung USB device.

The device is physically disconnected. Nothing was restored, flashed or rebooted.

## 3. First-boot marker

`__LSServerHasDoneFirstBootWork` is at VM `0x181cececc` in subcache `.01`; the
cleanup block tests it at `0x181cec4e4` (`cmn x8,#1; b.ne 0x181cecc68`). Its
persistent storage location and encoding were NOT identified from preserved
read-only evidence, and no before/after value exists for successful vs failed
boots. Repeated boots mutate the live HFSX volume (pristine head `c013173e...`,
current head `aee533e8...`), but no direct evidence connects that to this marker.
Not assumed responsible; no marker modification in this plan.

## 4. Exact reproduction procedure (only when device is attached)

STOP on any mismatch. Steps 1-3 are read-only.

Step 1 — identity (TWRP/recovery):
```
adb devices
adb shell 'getprop ro.product.model; getprop ro.product.device; getprop ro.bootloader; getprop ro.serialno'
```
Require `device=m30lte`, `bootloader=M305FDDU8CVK1`, `serial=320081735bb166a3`.

Step 2 — partition boundaries and BOOT:
```
adb shell 'readlink -f /dev/block/by-name/USERDATA'
adb shell 'blockdev --getsize64 /dev/block/by-name/USERDATA'   # 57038340096
adb shell 'blockdev --getsize64 /dev/block/by-name/BOOT'       # 33554432
adb exec-out 'dd if=/dev/block/by-name/BOOT bs=2048 count=7966 2>/dev/null' | sha256sum
```
Require USERDATA p28, BOOT p12, BOOT hash `629843b5...8c50`.

Step 3 — preserve current state (compressed prefix backup):
Host has 11 GB free; raw 57 GB copy impossible. The populated image region is the
first 21,474,836,480 B:
```
adb exec-out 'dd if=/dev/block/by-name/USERDATA bs=4M count=5120 2>/dev/null' \
  | gzip > /home/tejas/opencode-work/userdata-restore/current-userdata-prefix.img.gz
gzip -dc current-userdata-prefix.img.gz | sha256sum
```
Record that hash and pre-write HFSX head hash as rollback evidence. If backup
cannot be produced and verified, STOP.

Step 4 — restore pristine USERDATA (p28 only):
```
cat /home/tejas/opencode-work/userdata-restore/ios-root-20H392.img \
  | adb shell 'dd of=/dev/block/by-name/USERDATA bs=4M'
```
Expect 82319+0 records, 21,474,836,480 B copied.

Step 5 — verify restored USERDATA:
```
adb exec-out 'dd if=/dev/block/by-name/USERDATA bs=4M count=5120 2>/dev/null' | sha256sum
adb shell 'dd if=/dev/block/by-name/USERDATA bs=1 skip=1024 count=4 2>/dev/null | od -x'
```
Require full hash `5f2e2aa6...699b5` and HFSX magic `HX` v5. Re-check BOOT hash.
No SYSTEM/RECOVERY write at any point.

Step 6 — BOOT-only flash:
```
adb reboot download
heimdall detect
heimdall flash --BOOT validation/ios-candidate-v68-out/ios-boot.img --no-reboot
```
Exact accepted image, no other partition.

Step 7 — boot once and observe:
Observe visually at ~2, ~10 and ~25 minutes, matching the successful run's
checkpoints (11:29:38, 11:37:50, 11:52:49 IST). Success requires the user to
report a stable native iOS lockscreen (wallpaper, clock/date, unlock controls).

Step 8 — capture evidence:
After visual observation, return to recovery and pull pstore read-only:
```
adb exec-out 'cat /sys/fs/pstore/pmsg-ramoops-0' > ...
```
Accepted boot signature: `M30 FB ... pr=8 copied=70761600`; current failed boots
show `pr=4 copied=40435200`. Counters alone are not success criteria.

Rollback: if steps 1-5 fail, restore the compressed prefix backup with
`gzip -dc current-userdata-prefix.img.gz | adb shell 'dd of=/dev/block/by-name/USERDATA bs=4M'`
and re-verify its hash. Stock BOOT restore: verified backup
`469c12d2...441e78` via BOOT-only flash. Never write p20/p13.

## 5. Decision

Artifacts and procedure are ready. Execution is blocked solely because the device
is not attached. No new authorization requested; remaining prerequisite is
physical connection in recovery/download mode. No speculative patch, no kernel
build, no marker modification.
