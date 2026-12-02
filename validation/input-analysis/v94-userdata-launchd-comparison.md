# v94 — read-only current USERDATA launchd log comparison

READ-ONLY extraction from the live USERDATA HFSX volume. No mount, write,
flash, reboot, partition change, or filesystem repair was performed. Device was
in TWRP/recovery; identity verified (`SM-M305F`, `m30lte`, serial
`320081735bb166a3`, `/dev/block/mmcblk0p28`, 57,038,340,096 B).

## Exact method (all read-only)

```
python3 tools/m30_hfsx_read.py --no-identity-check info
python3 tools/m30_hfsx_read.py --no-identity-check lookup /var/log/launchd.log
# literal path lookup fails; catalog record lookup by (parent=306792, name=launchd.log)
# then fork extents read via adb exec-out dd if=/dev/block/by-name/USERDATA (READ only)
```

`tools/m30_hfsx_read.py` was audited: the only device access is
`adb exec-out dd ... 2>/dev/null` reading `/dev/block/by-name/USERDATA`; local
`open(..., "wb")` writes only the host output file. No device write path exists.

## Extracted files

| file | declared size | extracted | SHA-256 |
|---|---:|---:|---|
| `validation/physical-boot-test/20261130-userdata-launchd-compare/current-launchd-prefix.log` | 645,701 | 466,944 | `9d86da27c581b207a6ebd9d05b3689703b77220fd1cd85a4b55d996923e82cf3` |
| `current-launchd.log.1` | 346,392 | 346,392 | `4b7e03044574cb1f4358d61bf6ab48fc803716620b6e945041061d28a75de2ed` |
| `current-launchd.log.2` | 374,930 | 200,704 | `355b4b8ff5acd354423a4806946ebd0f3b42a4fc3cf4f164b5ecd72152a2fd02` |

Limitation: the current `launchd.log` fork declares 158 blocks but only 114
extent blocks are present; no HFS overflow extents were found for file_id
323453. The extracted prefix is valid through `16:12:32`; the tail is
**unavailable**, not invented.

## Side-by-side startup comparison

Timestamps use launchd's shifted clock (`1970-01-01` → `1969-12-31 16:00`).

| event | v73 `0004e79f_launchd.log` | v68t `0004e76f_launchd.log` | current prefix |
|---|---|---|---|
| Early boot complete | 16:00:08.244629 | 16:00:08.502490 | 16:00:08.625054 |
| SpringBoard spawned | 16:00:14.568502 pid 27 | 16:00:14.881819 pid 27 | 16:00:14.882448 pid 27 |
| backboardd spawned | 16:00:17.005922 pid 57 | 16:00:17.303282 pid 57 | 16:00:23.063687 pid 57 |
| lsd spawned | 16:02:31.268319 pid 103 | 16:00:33.290150 pid 98 | 16:00:34.081416 pid 98 |
| mobileactivationd spawned | 16:02:49.594991 pid 112 | — (log ends 16:01:15) | 16:00:51.907621 pid 109 |
| `exited due to` count | 71 | 7 | 84 |
| `throttled` count | 34 | 2 | 50 |
| `failed` count | 80 | 27 | 90 |
| log horizon | 16:11:19 | 16:01:15 | 16:12:32 (prefix only) |

Rotated current logs (`launchd.log.1`, `.2`) show the same ordering with
SpringBoard pid 27/26, backboardd pid 57, lsd pid 98/97 — so SpringBoard **does
launch** in the current volume. No `M30`-tagged diagnostic lines are present in
these host logs; those tags are kernel pmsg, not launchd.

## Correlated excerpts (current prefix, exact)

```
16:00:08.625054 (boot) Early boot complete. Continuing system boot.
16:00:14.882448 (com.apple.SpringBoard [27]) Successfully spawned SpringBoard[27] because system support
16:00:23.063687 (com.apple.backboardd [57]) Successfully spawned backboardd[57] because speculative
16:00:34.081416 (com.apple.lsd [98]) Successfully spawned lsd[98] because ipc (mach)
16:00:51.907621 (com.apple.mobileactivationd [109]) Successfully spawned mobileactivationd[109] because ipc (mach)
16:12:32.897203 (user/501) service inactive: com.apple.bluetoothd
```

No `launchd` timeout, crash, or fatal dependency failure for SpringBoard, lsd,
backboardd or mobileactivationd appears in the recoverable prefix. The last
recoverable startup event is mobileactivationd at 16:00:51; the last line is a
routine bluetoothd exit at 16:12:32.

## Framebuffer correlation

- Accepted v68 pstore: 8 presents, final `pr=8 copied=70,761,600`; lockscreen
  visually confirmed at ~10 min.
- Checkpoint pstore: 4 presents, final `pr=4 copied=40,435,200`; no lockscreen.
- Current launchd log shows SpringBoard and lsd **did launch** early. The 4-present
  boot therefore did **not** stop before SpringBoard startup, and the missing
  SpringBoard pstore marker is not evidence of a pre-launch stop.

## Strongest evidence-supported explanation

The current boot reached SpringBoard[27], backboardd[57], lsd[98] and
mobileactivationd[109]. The difference is not "no SpringBoard". What is proven:
1. presentation stopped at 4 presents / 40,435,200 B with `dirty=0`;
2. v91/v92 exact symbolication showed SpringBoard/lsd blocked in LaunchServices
   database reseeding and container/activation XPC work;
3. the live USERDATA volume has diverged from the pristine restored image
   (head hash now `aee533e8…54ec1b` vs pristine `c013173e…191b69`), so runtime
   LS state is plausibly different.

**Most likely:** the boot stalls during LaunchServices initialization after
SpringBoard and lsd have launched, not before SpringBoard startup. The launchd
logs do not contain enough internal LS state to prove which wait is terminal,
and the current `launchd.log` tail is missing, so no stronger claim is made.

## One recommended next step (risk stated)

Repeat the **same read-only extraction** after a future authorized boot, but
capture `launchd.log` immediately after: (a) the first framebuffer present and
(b) at +10 minutes, comparing the recoverable prefix each time. This is
read-only (no writes, no reboot by the harness, no image changes). Risk: none to
partitions; limitation is that HFS overflow extents are currently missing, so
the tail may again be unavailable. Do not patch the kernel until an internal
LS/container state record identifies a kernel-level cause.
