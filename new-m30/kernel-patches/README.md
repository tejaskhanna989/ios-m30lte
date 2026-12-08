# Qualcomm-free HakiOS XNU patch + Kconfig

`hakios-qualcomm-free.patch` applies to pinned HakiOS commit
`e72c3edd61e1fde30a1588fabdfb6c00b97b861e`. Its underlying XNU release is
`xnu-12377.121.6`, commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.
Original source + licenses + attribution remain in upstream HakiOS; this patch
contains no Qualcomm source, firmware, profile, hardware address, or M30 value.

Apply in a disposable checkout, **not** in read-only `references/`:

```sh
git apply --check /path/to/hakios-qualcomm-free.patch
git apply /path/to/hakios-qualcomm-free.patch
KCONFIG_FRAGMENTS='hakios qemu qualcomm-free' ./kernel/build.sh
```

The first transform verified Git-generated unified diffs. Only **30** Qualcomm
registration lines are removed from HakiOS `kernel/patches/0001-build.patch`:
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

**Status:** build/link not complete. Original 72-linker baseline + current
filtered-build diagnosis remain documented; this patch alone is not a
Qualcomm-free kernel + is not M30 hardware support. `m30lte` remains disabled.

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
