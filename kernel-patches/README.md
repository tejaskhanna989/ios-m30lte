# Qualcomm-free HakiOS XNU patch + Kconfig

`hakios-qualcomm-free.patch` applies to pinned HakiOS commit
`e72c3edd61e1fde30a1588fabdfb6c00b97b861e`. Its underlying XNU release is
`xnu-12377.121.6`, commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.
Original source + licenses + attribution remain in upstream HakiOS; this patch
contains no Qualcomm source, firmware, profile, hardware address, or M30 value.
The combined-core evidence, exact apply order, QEMU results, and the one pinned
`make check` contradiction are recorded in
`QUALCOMM_FREE_CORE_VERIFICATION.md`.

Apply in a disposable checkout, **not** in read-only `references/`:

```sh
git apply --check /path/to/hakios-qualcomm-free.patch
git apply /path/to/hakios-qualcomm-free.patch
git apply --check /path/to/hakios-qualcomm-free-core.patch
git apply /path/to/hakios-qualcomm-free-core.patch
# optional, for the pinned QEMU WAV helper test:
git apply --check /path/to/hakios-qemu-wav-finalize.patch
git apply /path/to/hakios-qemu-wav-finalize.patch
KCONFIG_FRAGMENTS='hakios qemu qualcomm-free' ./kernel/build.sh
```

`hakios-qualcomm-free-core.patch` is Git-generated and applies incrementally
after `hakios-qualcomm-free.patch` (same pinned HakiOS/XNU). It carries the
verified combined core rewires/fixes used for the clean scratch build+link and
QEMU checks below. It already contains the `xnu-kalloc-external.patch` kalloc
rewiring, so **do not apply `xnu-kalloc-external.patch` on top of core** (an
actual `osfmk/kern/zalloc.h` apply conflict was observed). Apply
`xnu-kalloc-external.patch` only as a standalone patch on pinned XNU/HakiOS
without `hakios-qualcomm-free-core.patch`. `hakios-qemu-wav-finalize.patch`
remains separate and applies after core.

The `hakios-qualcomm-free.patch` transform is a verified Git-generated unified
diff. Only **30** Qualcomm registration lines are removed from HakiOS
`kernel/patches/0001-build.patch`:
26 BSD + 4 IOKit. No other lines are removed + no other file is changed. The
patch applies cleanly; original-patched + filtered-patched XNU outputs differ
only by those registration lines. No hunk header was hand-edited.

`arch/arm64/configs/kconfig/qualcomm-free.config` (installed by this patch)
disables Qualcomm + Qualcomm-dependent providers, including:

- `ADRENO_A6XX`
- `BT_WCN_UART`, `BT_WCN6750`
- `QCOM_UFS`, `QCOM_BUTTONS`, `QCOM_RTC`, `QCOM_THERMAL`, `QCOM_CPUFREQ`,
  `QCOM_DDR_VOTE`, `QCOM_SCMI_PERF`
- `WIFI_WCN6750`, `AUDIO_DSP`, `MODEM_SM7325`
- `SPEAKER_AMPS`, `HAPTIC`, `IMU_LSM6DSO`, `CAMERA_SM7325`, `TORCH`
- Qualcomm touchscreen providers + `BACKLIGHT`, `BATTERY_FROM_LOADER`

Generated-Kconfig verification passed `CONFIG_BT_WCN6750=0`, all Qualcomm
`QCOM_*` disables tested, `CONFIG_ADRENO_A6XX=0`, `CONFIG_WIFI_WCN6750=0`,
`CONFIG_AUDIO_DSP=0`, `CONFIG_MODEM_SM7325=0`, `CONFIG_IOKIT_GPU=0`,
`CONFIG_IOKIT_BLUETOOTH=0`, `CONFIG_IOKIT_MEDIA=0`, + retained
`CONFIG_VIRTIO_INPUT=1`, `CONFIG_VIRTIO_SOUND=1`, `CONFIG_VIRTIO_BLK=1`.
No generated header was hand-edited.

**Status (verified scratch, not complete, not M30):** applying
`hakios-qualcomm-free.patch` + `hakios-qualcomm-free-core.patch` +
`hakios-qemu-wav-finalize.patch` in a clean disposable HakiOS checkout
(`e72c3edd61e1fde30a1588fabdfb6c00b97b861e`, XNU `xnu-12377.121.6`
`ac9718fb1af618d5ce8678d0dc6e8a58f252216f`) produced a clean combined build and
link for `BCM2837`/`DEVELOPMENT`/`ARM64` with
`KCONFIG_FRAGMENTS='hakios qemu qualcomm-free'` and
`LDFLAGS_KERNEL_ONLY+=-Wl,--error-limit=0`: `mach.development.bcm2837`
(Mach-O arm64 executable, `NOUNDEFS|PIE`), `nm -u`/`llvm-nm -u` 0 undefined,
original-72 list eliminated (0 remaining). The measured scratch artifact was
`size=18438280` `sha256=1f88498e8c6fc8179575cb22963e6569afd5e724018cf348b65ca2d59f6c43c0`
(measured by `stat`+`sha256sum`; no artifact committed). Required sequential
QEMU `qemu-virt`/`BCM2837` checks passed on that exact artifact: boot `status=0`,
SMP `status=0` (`all started: 4 processors running`, `hw.ncpu=4`/`hw.activecpu=4`,
and 1-CPU case), POST `status=0` (`34 tests, 1433 checks passed, 0 failed`),
helpers `status=0` (`7 tests OK`), separate Kconfig check `status=0`,
sound 440 Hz / screen draw-framebuffer swap / no-panic checks passed in their
recorded logs. QEMU is not M30 hardware.

The scratch build was made with theos' cctools `ld64-609` (`THEOS` set,
`TOOLCHAIN=cctools`); the same corrected patch set, through LLVM's `ld64.lld`
(`XNU_CLANG_DIR=/usr/bin`), was also relinked (artifact `size=17484280`
`sha256=05cccf513811114ae5588c8644e4c3a6e31c6f10e2f480159e7f0aea71dd0e60`) and the
undefined symbols it left were resolved through the alias list.

The legacy-VM forwarding block that the earlier core patch added to
`osfmk/vm/vm_user.c` was found to collide with the upstream alias mechanism
(see `QUALCOMM_FREE_CORE_VERIFICATION.md`, "theos cctools `ld64` — the linker
correction"): with `TOOLCHAIN=cctools` the full build + relink failed at the final
link with `ld: 6 duplicate symbols for architecture arm64`. Removing it was
verified to be the source-side correction; both toolchains then link with 0
undefined and the cctools artifact passed the layout and QEMU checks above.

`make check` is **not clean** due one pinned contradiction:
`workbench/boards_test.py` `Repository.test_the_repository_names_no_phone`
expects only `['README.md','_template','qemu-virt']` but the pinned tracked
`arch/arm64/boot/dts/redmi-note-10-je/*` exists (extra `redmi-note-10-je`). This patch set does not rename/delete
that pinned source and does not weaken the
test. Other scanned `make check` suites/checks passed in the recorded run.

This is still not a Qualcomm-free product claim, not complete bring-up, and not
M30 hardware support. `m30lte` remains disabled (`features = <>;`). No physical
M30 testing/flashing/boot was performed.
