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
`size=16858696` `sha256=555a88afe79e7c8582de38fe7013cc6b2a10dc522020ab169fbb96e7bff7ffa2`
(measured by `stat`+`sha256sum`; no artifact committed). Required sequential
QEMU `qemu-virt`/`BCM2837` checks passed on that exact artifact: boot `status=0`,
SMP `status=0` (`all started: 4 processors running`, `hw.ncpu=4`/`hw.activecpu=4`,
and 1-CPU case), POST `status=0` (`34 tests, 1480 checks passed, 0 failed`),
helpers `status=0` (`7 tests OK`), separate Kconfig check `status=0`
(`KCONFIG_OFF 23 kconfig-off 23 full True`, `board_column_zero True`), sound
440 Hz / screen draw-framebuffer swap / no-panic checks passed in their recorded
logs. QEMU is not M30 hardware.

`make check` is **not clean** due one pinned contradiction:
`workbench/boards_test.py` `Repository.test_the_repository_names_no_phone`
expects only `['README.md','_template','qemu-virt']` but pinned tracked
`arch/arm64/boot/dts/redmi-note-10-je/*` exists (extra `redmi-note-10-je`).
This patch set does not rename/delete that pinned source and does not weaken the
test. Other scanned `make check` suites/checks passed in the recorded run.

This is still not a Qualcomm-free product claim, not complete bring-up, and not
M30 hardware support. `m30lte` remains disabled (`features = <>;`). No physical
M30 testing/flashing/boot was performed.

## Verified generic XNU allocator rewiring

`xnu-kalloc-external.patch` applies after `kernel/assemble.sh` + (optionally)
`hakios-qualcomm-free.patch` to pinned HakiOS. It is a Git-generated XNU patch
for `osfmk/kern/zalloc.h`, not a new provider. In `zalloc`, `zalloc_noblock`,
`zalloc_flags`, + `__kalloc_type_impl`, calls for `kalloc_type_view_t` select
XNU’s real `kalloc_type_impl_external`; `zfree` selects real
`kfree_type_impl_external` only when `XNU_KERNEL_PRIVATE` is absent + retains
`kfree_type_impl` for XNU kernel + retains `kalloc_type_impl_internal` +
`kfree_type_impl_internal` + `kalloc_type_impl` + `kfree_type_impl` routing.
Matching `extern` declarations are added. Repeated matching declarations later
in `kern/kalloc.h` are valid + upstream providers in `osfmk/kern/kalloc.c`
remain in place. No symbol is hidden + no caller test removed.

**Verified clean scratch test** from pinned XNU + original `0001`, applying
`hakios-qualcomm-free.patch` + `xnu-kalloc-external.patch`, building
`BCM2837` / `DEVELOPMENT` / `ARM64`, KCONFIG `hakios qemu qualcomm-free`, full
`ld64.lld --error-limit=0` link attempt: **58 → 56 undefined symbols**. Removed
only `_kalloc_type_impl`, `_kfree_type_impl`; no newly exposed + no non-linker
compiler error. Independent application + output equality passed. **Not** a
linked kernel + no QEMU + no M30 + no Qualcomm-free proof beyond this test.
