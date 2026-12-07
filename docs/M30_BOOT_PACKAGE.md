# M30LTE (SM-M305F) boot package, recovery, and diagnostics

Target: Samsung Galaxy M30 `SM-M305F` (`m30lte`, Exynos 7904 / S5E7904),
iOS 26.5 / XNU `xnu-12377.121.6` / Darwin 25.5.0.

Status: **software build path and packaging are validated; physical boot is NOT
verified by this repository's automation.** Everything below is a read-only
software/host workflow unless the operator explicitly chooses to flash a device.
No hardware values are invented: unresolved facts are listed as blockers and the
shim's readiness gate rejects them.

---

## 1. Artifact identity

| Artifact | SHA-256 | Notes |
| --- | --- | --- |
| kernel `a42c4b7575…3de7a6` | `a42c4b75750ccb00a202d214ead5bb483246b01f3760e6bab4350bf3953de7a6` | earlier successful 19-patch kernel (18,739,704 B), run 47665913145 |
| kernel `93545a9a…b07a6c` | `93545a9aac2e03b2558bba9361d2bd46b1f09e2b389c80d8a45d7982adb07a6c` | later 19-patch kernel (18,739,704 B), run 47671893346 |
| authoritative ADT | `2dc36c056e62a563bc5b2262c296d8731e1d8ad9e804d388054c156cec7bd577` | 10,180-byte (`0x27c4`) blob in `tools/authoritative/m30_adt_expected.adt`; same array embedded by patch `9998b` |

Both kernels report `LC_BUILD_VERSION platform ios, minos 26.5, sdk 26.5`.
CI now **fails** if the produced kernel is not iOS or not 26.5 (`tools/verify_m30_kernel.py`
and the artifact step in `.github/workflows/xnu-tahoe-build.yml`). Kernel
artifacts are retained for 90 days so these hashes stay reproducible.

Do not overwrite the `a42c4b…` kernel. New builds are separate artifacts.

### ADT provenance (why two hashes exist)

- `2dc36c05…` is the authoritative `m30_adt_expected[]` array (10,180 B).
  `tools/mkadt.py` now emits exactly these bytes by default, and
  `tools/test_adt_consistency.py` proves tracked blob == embedded array.
- `75ec0700…` is the old donor file
  `validation/xnu-handoff-fix/.../inputs/m30lte_gicv2_20261117.adt`
  (D22AP primary). It is a **reference only**, not the source of the embedded
  array, and is not substituted for it.
- Synthetic trees (`--synthetic`, `--qemu`) are deterministic and clearly
  labelled; they are never claimed to be byte-identical to the authoritative ADT.

The runtime restore (`sweet_early_adt_readback`) rewrites only when
`dt_size == 0x27c4`; a RAMDisk-augmented ADT is longer and therefore skips that
mitigation rather than being corrupted by a prefix write.

---

## 2. Boot package layout

The package is an Android boot image v2 containing the **shim** as the kernel
and the **M30LTXNU payload** as the ramdisk. The shim is the bootloader-side
loader; XNU is inside the payload.

```
boot.img (header v2)
├── kernel  = shim/out/Image          (position-independent arm64 shim)
└── ramdisk = M30LTXNU payload         (built by tools/mkpayload.py)
              ├── kernel Mach-O segments + optional md0 ramdisk
              ├── authoritative ADT (0x27c4, optionally + memory-map RAMDisk)
              └── boot_args built at runtime behind the kernel
```

### M30LTXNU v1 payload header (little endian)

| Offset | Field |
| --- | --- |
| `0x000` | `magic[8] = "M30LTXNU"` |
| `0x008` | `u32 version = 1`, `u32 nsegs` (≤ 64) |
| `0x010` | `u64 virt_base`, `u64 entry_va` |
| `0x020` | `u64 adt_off`, `u64 adt_size` |
| `0x030` | `u64 kernel_end_va` (page aligned, includes md0 ramdisk) |
| `0x038` | `u64 phys_base`, `u64 mem_size` (from ADT `/chosen dram-base/size`) |
| `0x048` | `char cmdline[1024]` |
| `0x448` | `seg[nsegs] { u64 vmaddr, vmsize, file_off, file_size }` |

`shim/payload.h` is the single source of truth for this layout and for all
validation; `shim/loader.c` and the host test `shim/payload_test.c` compile the
same code.

### `boot_args` contract (XNU 12377)

`pexpert/pexpert/arm64/boot.h` sets `BOOT_LINE_LENGTH 1024`, so the struct is
**1152 bytes**:

| Field | Offset |
| --- | --- |
| `Revision`, `Version` | 0 |
| `virtBase`, `physBase`, `memSize`, `topOfKernelData` | 8 |
| `Video` (48 B) | 40 |
| `machineType` | 88 |
| `deviceTreeP` | 96 |
| `deviceTreeLength` | 104 |
| `CommandLine[1024]` | 108 |
| `bootFlags` | 1136 |
| `memSizeActual` | 1144 |

The shim sets `bootFlags = 0` and `memSizeActual = mem_size`, and passes
`x0 = boot_args` physical address. `_start_first_cpu` then forms the kernel VA.
The earlier 608/736 layout was wrong for this XNU; it only "worked" through
XNU's `memSizeActual ? memSizeActual : mem_size` fallback.

### Handoff assumptions (still hardware-dependent)

- ABL enters at EL1 with MMU/D-cache off and `x0` = DTB pointer.
- The DTB has `/chosen/linux,initrd-start` and `linux,initrd-end` describing
  where ABL placed the ramdisk (the payload).
- The shim does not write `SCTLR_EL1`, `TTBR*`, `TCR_EL1`, `MAIR_EL1`, or
  `VBAR_EL1`; XNU does that.
- `deviceTreeP` is supplied as a kernel VA (`virt_base + (adt_pa - phys_base)`),
  matching the `M30_ADT_KVA_DELTA` used by the restore patch.

If any of these is false on the real bootloader, the shim stops and prints a
reason; it does not guess.

---

## 3. Build (host, no device)

```sh
# 1. Shim (needs aarch64-linux-gnu-gcc, mkbootimg, cpio; builds host tests too)
shim/build.sh qemu                      # diagnostics-only image
shim/build.sh /path/to/m30_payload.bin  # boot image with XNU payload

# 2. Payload from a kernel Mach-O and the authoritative ADT
python3 tools/mkadt.py /tmp/m30_adt.bin          # authoritative bytes by default
python3 tools/mkpayload.py /path/to/kernel.m30lte /tmp/m30_adt.bin /tmp/m30_payload.bin
python3 tools/mkpayload.py kernel adt payload --ramdisk /path/to/root.img  # optional md0

# 3. Prove the three ADT views agree
python3 tools/analyze_adt.py
```

`mkadt.py` modes:

- default: authoritative embedded ADT (exact bytes, SHA `2dc36c05…`);
- `--synthetic`: deterministic synthetic M30 tree for experiments;
- `--qemu`: deterministic synthetic QEMU `virt` tree;
- `--seed HEX|STR` / `M30_ADT_SEED`: synthetic only; ignored for authoritative.

### Validation commands

```sh
python3 tools/test_adt_consistency.py      # ADT provenance/generation/restore
python3 tools/test_exynos7904.py           # Exynos 7904 config + honesty gate
python3 tools/test_handoff_trace.py        # boot_args/payload/handoff contract
python3 tools/test_shim_packaging.py [kernel]  # packaging + optional kernel contract
gcc -O1 -Wall -Wextra -Werror -o /tmp/p shim/payload_test.c && /tmp/p
gcc -O1 -Wall -Wextra -Werror -o /tmp/f shim/fdt_test.c shim/fdt.c && /tmp/f
```

CI (`shim-packaging-test.yml`) runs these plus a freestanding cross-compile and
rejects any `R_AARCH64_ABS64/ABS32` relocation in a C object. The shim is linked
at 0 and loaded at a non-zero address, so absolute pointers would be wrong; the
device config is reached through `m30_device()` and all strings are inline
arrays.

---

## 4. Recovery

The agent does not flash, reboot, or write partitions. If a physical attempt is
made, recover with the **original BOOT backup** already preserved in this
project; do not use a boot image from this repository as the recovery image.

1. Power off (hold Power; do not enter a boot loop repeatedly).
2. Enter download mode (Vol-Down + Home + Power) and connect USB.
3. Flash the preserved stock `BOOT` image with Odin/Heimdall exactly as backed
   up. Do not flash `USERDATA`, `SYSTEM`, or `RECOVERY` to recover a failed boot.
4. Reboot to system and confirm the device is back to stock before any retry.
5. Keep the previous successful kernel artifact (`a42c4b…`) and note the new
   kernel hash for the attempt.

If download mode is unavailable, use the project's documented Samsung recovery
path (see `NOTES.md`); no automated recovery is performed here.

---

## 5. Remaining hardware-dependent blockers

These are explicitly unresolved and the readiness gate rejects them; none are
invented or borrowed from A30/A55:

- ABL incoming `x0`–`x3`, exception level, MMU/cache state.
- Real Samsung DTB address/format; whether the boot-image DTB or ABL's own DTB
  is passed; `/chosen linux,initrd-*` presence and width.
- RAM reservations outside the kernel-managed window; total DRAM
  `0x3DA00000` vs kernel-window `0x3D900000` (last 1 MiB excluded).
- `restart_reason`, `restart_magic`, `PSHOLD`.
- `CNTFRQ_EL0` / timebase.
- PSCI version and function behaviour on M30.
- `machineType`.
- GICv2 bases/sizes and INTIDs as observed on hardware
  (`0x12301000/0x12302000`, vtimer 27) are evidence-tracked but not re-verified.
- Framebuffer base/geometry (`0xEC000000`, 1080×2340, stride 4320).
- `M30_ADT_KVA_DELTA` and the restore path on hardware.
- Whether ABL accepts the boot image and ever jumps to the shim.
- Whether XNU executes at all; previous user-observed progress is recorded in
  `NOTES.md` and is not re-claimed here.

`shim/devices/m30lte.c` keeps `hardware_verified = 0` and a non-empty
`unresolved` list. `loader_boot()` refuses to hand off unless an explicit
`M30_ALLOW_UNVERIFIED_BOOT=1` evidence build is compiled. Do not ship that
override as a normal image.

---

## 6. Boot diagnostics and pstore

**Credit:** the pstore/pmsg capture-and-decode workflow in this project —
`tools/m30_bootlog.py`, `tools/decode_pmsg.py`, `tools/M30_BOOTLOG.md`, and the
kernel console mirror patch `0406-m30-console-pmsg-mirror.patch` — is the user's
own invention. It is preserved and credited here; the boot-path work above does
not replace or relicense it.

Safe use in diagnostics:

```sh
python3 tools/m30_bootlog.py selftest          # offline, no device
python3 tools/m30_bootlog.py inspect <file>    # decode a saved capture
python3 tools/m30_bootlog.py start             # recovery device over ADB, read-only pull
```

The tool only reads `/sys/fs/pstore/pmsg-ramoops-0` from a device already in
recovery. It does not flash, reboot, or write partitions. The pmsg zone
(`0x92404000`, 16 KiB) and ramoops layout are documented in
`tools/M30_BOOTLOG.md`; treat them as device evidence, not as values to invent
for another device.

Boot diagnostics are intentionally separate from the readiness gate: a capture
can prove how far a boot got, but it does not make an unresolved hardware value
verified.
