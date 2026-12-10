# Qualcomm-free combined core verification

**Status: verified scratch build/check evidence plus fresh-clone patch application
check. Not complete bring-up. Not M30 hardware support. No physical testing. No artifact or
log committed.** One pinned `make check` contradiction remains and is documented below; no test
was weakened, renamed, or deleted.

## Pins and scope

- HakiOS `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`, underlying XNU `xnu-12377.121.6`, commit
  `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`.
- Generic `BCM2837` / QEMU `qemu-virt`, `DEVELOPMENT`, `ARM64`, `KCONFIG_FRAGMENTS='hakios qemu qualcomm-free'`,
  `LDFLAGS_KERNEL_ONLY+=-Wl,--error-limit=0`.
- Two Mach-O toolchains exercised in the recorded scratch work: theos cctools `ld64-609`
  (`THEOS=…/theos`, `TOOLCHAIN=cctools`) and LLVM's `ld64.lld` 23.1.5 (`XNU_CLANG_DIR=/usr/bin`,
  `TOOLCHAIN=llvm`).
- QEMU `BCM2837` results are **not** M30 results. `m30lte` stays disabled (`features = <>;`); no M30
  address, interrupt, clock, GPIO, memory, display, storage, touchscreen, key, or firmware value was
  added.

## Toolchains

- cctools: theos iOS toolchain `iOSToolchain-x86_64.tar.xz`, sha256
  `a72a7a577e2fbe2838b6b5e9c72034fa7d114af96f0e1d4b016f18730ce4056e` (scratch copy,
  not committed); `ld` = `ld64-609` (BUILD 18:23:25 Sep 6 2023), LLVM 11.1.0, TAPI 1100.0.11; it
  accepts `-static -pie -image_base -segaddr -segment_order -segprot`.
- lld: LLVM `ld64.lld` 23.1.5; pinned `kernel/build.sh` states that
  LLVM's `ld64.lld` does not implement `-image_base`, `-segaddr`, or `-segment_order`, so the linked
  kernel "is not laid out as cctools' ld64 lays it out. Do not boot it."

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

### theos cctools `ld64` — the supported path, after the linker correction

A clean disposable combined HakiOS checkout plus `kernel/assemble.sh` and a full build produced:

- `mach.development.bcm2837`, Mach-O 64-bit arm64 executable,
  flags `NOUNDEFS|PIE`.
- `nm -u` / `llvm-nm -u` / build undefined scan: **0** undefined symbols.
- Build had **0** non-linker compiler errors; `kextsymboltool` built.
- Measured QEMU artifact (`stat` + `sha256sum`; scratch only, not committed):
  `size=18438280`
  `sha256=1f88498e8c6fc8179575cb22963e6569afd5e724018cf348b65ca2d59f6c43c0`.
- Measured layout with `.phase5d/tools/macho_layout.py`: **36/36 checks passed** —
  `__TEXT` at the image base `0xfffffff007004000`, `__PRELINK_TEXT` present, at the reserved
  prelink `0xfffffff004004000`, and empty; `MH_NOUNDEFS|PIE`; no dyld-only load commands;
  `LC_UNIXTHREAD` entry `0xfffffff00753e4a8`; segments in `-segment_order` order with `__LINKEDIT`
  last; protections and file ranges as expected.

### theos cctools `ld64` — the linker correction

The full cctools build failed at the final link with:

```
ld: 6 duplicate symbols for architecture arm64
duplicate symbol '_mach_vm_remap' in:
    .../BUILD/obj/DEVELOPMENT_ARM64_BCM2837/osfmk/DEVELOPMENT/vm_user.o
...
ld: 6 duplicate symbols for architecture arm64
```

`_mach_vm_allocate`, `_mach_vm_deallocate`, `_mach_vm_map`, `_mach_vm_remap`,
`_vm_allocate` and `_vm_map` were each named twice, in the same object.

Root cause: the combined core patch added real forwarding implementations to
`osfmk/vm/vm_user.c` (via `kernel/patches/0005-vm.patch`) for those six legacy VM API
names. Upstream XNU arm64 exports those public names as *linker aliases* of the
`_external` providers (`config/Private.arm64.exports`:
`_mach_vm_remap:_mach_vm_remap_external`, and the `mach_vm_allocate` /
`mach_vm_deallocate` / `mach_vm_map` / `vm_allocate` / `vm_map` set), which
cctools' `ld64` resolves through `-alias_list`.

With cctools `ld64` the alias and the added definition collide, and the
correct behaviour is the linker's error, not a workaround.

Fix: drop the added legacy-VM forwarding block so the upstream alias mechanism
is the single source of those names. The change is in the source patch set, not in
any linker flag, in a suppression, or in a stub: the real `_external` providers
stay, and the public names are the upstream aliases. After the fix the cctools
build relinked cleanly, and the same removal let LLVM's `ld64.lld` resolve the
same names through its own alias path (identical symbol addresses).

After the correction: `kernel/verify.sh` in the scratch tree:
`ok: xnu-12377.121.6 + 206 overlay files + 7 patches assemble and export back unchanged`.

### LLVM's `ld64.lld` — compile/link path, after the same correction

A fresh rebuild of the same corrected patch set (LLVM `ld64.lld`, `XNU_CLANG_DIR=/usr/bin`)
linked:

- artifact: `size=17484280`
  `sha256=05cccf513811114ae5588c8644e4c3a6e31c6f10e2f480159e7f0aea71dd0e60`;
- Mach-O 64-bit arm64 executable, flags `NOUNDEFS|PIE`; **0** undefined symbols; the six names
  resolved through the alias list (e.g. `_mach_vm_remap` == `_mach_vm_remap_external` ==
  `0xfffffff0074bac80`).

Layout: **34/36 checks passed** — the two known lld deviations remain (the `__PRELINK_TEXT` landing
at `0xfffffff008134000` instead of the reserved prelink, and the `-segment_order` placement of the
`__DATA` / `__BOOTDATA` / `__KLD` / `__KLDDATA` / `__LAST` / `__LASTDATA_CONST` segments).
Neither changes the QEMU-booted behaviour of these artifacts, and the pinned
`kernel/build.sh` caveat still stands: the lld-linked kernel is not laid out as cctools' `ld64`
lays it out; do not boot it.

`make check` after the correction is being re-run on the corrected tree (see "make check").

## QEMU checks on the exact cctools artifact

Run sequentially on the artifact with the measured SHA-256 above. All recorded runs exited `0`; no run contained a `FAIL` line and no run panicked. Complete raw logs remain in disposable scratch only.

| Check | Result | Key observed output |
| --- | --- | --- |
| `qemu_boot_test.sh` | `status=0` | `board: qemu-virt`, XNU `12377.121.6`, `2 processors running`, root/APFS/launchd/shell, virtio keyboard+tablet+net+blk+sound, `440 Hz` tone check, screen draw/framebuffer swap check, `ok no panic`, first process within 20 s (PASS) |
| `qemu_smp_test.sh` | `status=0` | `all started: 4 processors running`, `hw.ncpu=4`, `hw.activecpu=4`; one-processor `all started: 1 processor running`, `hw.ncpu=1`; `ok no panic` |
| `qemu_post_test.sh` | `status=0` | `34 of the kernel's tests, 1433 checks passed, 0 failed` |
| `qemu_helpers_test.py` | `status=0` | `Ran 7 tests ... OK`; sound `439.5 Hz for 1.00 s (asked: 440 Hz); screen draw helper passed |
| separate Kconfig check | `status=0` | `KCONFIG_OFF 23 kconfig-off 23 full True`; `board_column_zero True`; no panic |
| sound `440 Hz` check | `status=0` | virtio sound device, valid `RIFF`/`WAVE`/`fmt`/`data` WAV output, requested `440 Hz` observed |
| screen/framebuffer check | `status=0` | user-space draw reaches `MiniIOSurface` and `MiniIOMobileFramebuffer` swap |
| no-panic check | PASS | `ok no panic` in boot, SMP, POST, Kconfig, sound, and screen runs |

## `make check` — one pinned contradiction

Full `make check` exited `2` in the recorded run. Exactly one reported failure was in the pinned
test:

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

A re-run of `make check` is in progress on the corrected tree
(`.phase5d/logs/cctools-makecheck2.log`); the single pinned contradiction above
is the only failure recorded in the earlier full run and is unchanged by this
correction.

## Original 72 linker symbols

The original 72-entry pinned linker-undefined baseline is classified in
`../PHASE5B_VERIFICATION.md`. The verified combined build has none of the
original 72 entries unresolved: eliminated `72`, remaining `0`; current
`nm -u` and `llvm-nm -u` undefined totals are `0`. The six names that the
removed forwarding block had added are among those resolved by the upstream
linker aliases.

## Boundaries

- No completion, Qualcomm-free product, native M30 boot, storage, display,
  touch, power, or Darwin-on-M30 claim.
- No generated image, kernel artifact, QEMU log, or scratch tree is committed.
- No source removal beyond the already documented **30** Qualcomm registration
  lines in `hakios-qualcomm-free.patch`; the legacy-VM forwarding block removed
  from the core patch is a correction to the same patch set (the aliases are the
  upstream mechanism), not an additional registration removal.
- No physical M30 testing/flashing/boot was performed in this session;
  `m30lte` remains disabled (`features = <>;`).
