# Qualcomm-free combined core verification

**Status: verified scratch build/check evidence plus fresh-clone patch
application check. Not complete bring-up. Not M30 hardware support. No physical
testing. No artifact or log committed.** One pinned `make check` contradiction
remains and is documented below; no test was weakened, renamed, or deleted.

## Pins and scope

- HakiOS `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`, underlying XNU
  `xnu-12377.121.6`, commit `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.
- Generic `BCM2837` / QEMU `qemu-virt`, `DEVELOPMENT`, `ARM64`, `TOOLCHAIN=llvm`,
  `KCONFIG_FRAGMENTS='hakios qemu qualcomm-free'`,
  `LDFLAGS_KERNEL_ONLY+=-Wl,--error-limit=0`.
- QEMU `BCM2837` results are **not** M30 results. `m30lte` stays disabled
  (`features = <>;`); no M30 address, interrupt, clock, GPIO, memory, display,
  storage, touchscreen, key, or firmware value was added.
- No Qualcomm/MediaTek/donor hardware source, profile, or firmware was reused;
  no stubs or no-op providers were introduced to hide unresolved symbols.

## Apply order

From a clean disposable HakiOS checkout (`git apply` order; `--check` first):

```sh
git apply --check hakios-qualcomm-free.patch
git apply          hakios-qualcomm-free.patch
git apply --check hakios-qualcomm-free-core.patch
git apply          hakios-qualcomm-free-core.patch
git apply --check hakios-qemu-wav-finalize.patch
git apply          hakios-qemu-wav-finalize.patch
```

`hakios-qualcomm-free-core.patch` is Git-generated and incremental to the
`hakios-qualcomm-free.patch` baseline. It already contains the
`xnu-kalloc-external.patch` kalloc rewiring. **Do not apply
`xnu-kalloc-external.patch` on top of core**: an actual `osfmk/kern/zalloc.h`
apply check fails, as expected. `hakios-qemu-wav-finalize.patch` is kept
separate and applies after core.

Fresh-clone application result: `git apply --check` and `git apply` passed for
the three ordered patches on a fresh pinned HakiOS clone; applying
`xnu-kalloc-external.patch` afterwards produced the documented expected
`osfmk/kern/zalloc.h` conflict.

## Build and link (scratch)

A clean disposable combined HakiOS checkout plus `kernel/assemble.sh` and a full
build produced:

- `mach.development.bcm2837`, Mach-O 64-bit arm64 executable,
  flags `NOUNDEFS|PIE`.
- `nm -u` / `llvm-nm -u` / build undefined scan: **0** undefined symbols.
- Build had **0** non-linker compiler errors; `kextsymboltool` built.
- Measured QEMU artifact (`stat` + `sha256sum`; scratch only, not committed):
  `size=16858696`
  `sha256=555a88afe79e7c8582de38fe7013cc6b2a10dc522020ab169fbb96e7bff7ffa2`.
- `kernel/verify.sh`: PASS (pinned XNU + overlays + patches round-trip).
- `kernel/syntax-check.sh`: PASS with generated XNU + DriverKit headers:
  `92` compile checks + `11` pinned `kernel/syntax-check.skip`, `0` failed.
- `kernel-export.sh`: PASS in disposable scratch.

Fresh-clone promotion check: a new clean clone of pinned HakiOS was patched in
the documented order, then `kernel/verify.sh`, `kernel/syntax-check.sh`, and a
full `kernel/build.sh -j4` build were run again. All passed; the build produced
`size=16858696` and a different measured sha256
`1afe3aafc2616b04969759be3ef7ebc1c68189297aef048f1f296f5f9589cafc`, with
`0` `nm -u` / `llvm-nm -u` undefined symbols. The hash differs from the QEMU
artifact because this build is not bit-for-bit reproducible (build metadata/
paths); no source difference is claimed. The sequential QEMU results below are
for the exact `555a…` artifact, not the later `1afe…` artifact.

The recorded clean-build logs are disposable scratch evidence; they are
intentionally not committed as artifacts. The combined artifact was built from
the verified patch set above.

Linker caveat: pinned `kernel/build.sh` states that LLVM's `ld64.lld` does not
implement `-image_base`, `-segaddr`, or `-segment_order`, so the linked kernel
"is not laid out as cctools' ld64 lays it out. Do not boot it." Both the
QEMU-tested `555a…` artifact and the fresh `1afe…` rebuild were linked this way
(`TOOLCHAIN=llvm`) and neither build log contains a compiler or linker error.
The QEMU results above are therefore evidence for the lld-linked kernel only;
they say nothing about a cctools-`ld64`-linked layout.

## QEMU checks on the exact artifact

Run sequentially on the artifact with the measured SHA-256 above. All recorded
runs exited `0`; no run contained a `FAIL` line and no run panicked. Complete
raw logs remain in disposable scratch only.

| Check | Result | Key observed output |
| --- | --- | --- |
| `qemu_boot_test.sh` | `status=0` | `board: qemu-virt`, XNU `12377.121.6`, `2 processors running`, root/APFS/launchd/shell, virtio keyboard+tablet+net+blk+sound, `440 Hz` tone check, screen draw/framebuffer swap check, `ok no panic` |
| `qemu_smp_test.sh` | `status=0` | `all started: 4 processors running`, `hw.ncpu=4`, `hw.activecpu=4`; one-processor `all started: 1 processor running`, `hw.ncpu=1`; `ok no panic` |
| `qemu_post_test.sh` | `status=0` | `34 of the kernel's tests, 1480 checks passed, 0 failed` |
| `qemu_helpers_test.py` | `status=0` | `Ran 7 tests ... OK`; sound `439.5 Hz for 1.00 s (asked: 440 Hz)`; screen draw helper passed |
| separate Kconfig check | `status=0` | `KCONFIG_OFF 23 kconfig-off 23 full True`; `board_column_zero True`; no panic |
| sound `440 Hz` check | `status=0` | virtio sound device, valid `RIFF`/`WAVE`/`fmt`/`data` WAV output, requested `440 Hz` observed |
| screen/framebuffer check | `status=0` | user-space draw reaches `MiniIOSurface` and `MiniIOMobileFramebuffer` swap |
| no-panic check | PASS | `ok no panic` in boot, SMP, POST, Kconfig, sound, and screen runs |

## `make check` — one pinned contradiction

Full `make check` exited `2` in the recorded run. Exactly one reported failure
was in the pinned test:

- `workbench/boards_test.py`, `Repository.test_the_repository_names_no_phone`.
- Expected directory names under `arch/arm64/boot/dts/`:
  `['README.md', '_template', 'qemu-virt']`.
- Actual:
  `['README.md', '_template', 'qemu-virt', 'redmi-note-10-je']`; `extra` is
  `['redmi-note-10-je']`, `missing` is empty.
- `arch/arm64/boot/dts/redmi-note-10-je/{README.md,board.dts,soc.dtsi}` is
  tracked at the pinned HakiOS commit.
- Suite result: `Ran 86 tests`, `failures=1`.

This patch set does not rename or delete the pinned source, does not skip or
edit the test, and does not weaken `make check`. The other scanned suites/checks
in the recorded run passed, including `kernel-verify`, `kernel-syntax`,
`drivers_kconfig_test`, `psci_smp_test`, `haptic_driver_test`, and
`ufs_native_read_test`.

## Original 72 linker symbols

The original 72-entry pinned linker-undefined baseline is classified in
`../PHASE5B_VERIFICATION.md`. The verified combined build has none of the
original 72 entries unresolved: eliminated `72`, remaining `0`; current
`nm -u` and `llvm-nm -u` undefined totals are `0`.

## Boundaries

- No completion, Qualcomm-free product, native M30 boot, storage, display,
  touch, power, or Darwin-on-M30 claim.
- No generated image, kernel artifact, QEMU log, or scratch tree is committed.
- No source removal beyond the already documented **30** Qualcomm registration
  lines in `hakios-qualcomm-free.patch`; conditional pinned content remains
  conditional and no additional name-based removal is claimed.
