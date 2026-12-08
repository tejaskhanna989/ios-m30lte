# Phase 4 verification — XNU `12377.121.6` + `m30lte` skeleton

## Scope + current status

**Status: partial foundation; Phase 4 not fully achieved; no Phase 5.**

What exists in `new-m30/` is an independently created, disabled `m30lte` board +
SoC skeleton, hardware evidence ledger, XNU/HakiOS pin + attribution, `LICENSES`,
and `NOTICE`. A complete Qualcomm-free **built-in `new-m30/` source + build
infrastructure** baseline has **not** been established. The checks below were
run on disposable `.baseline` / `.m30-staging` copies inside `new-m30/`; scratch
has been removed.

`old-main/`, all `references/`, `main`, and `old-main` are unchanged. No source
or hardware driver is activated for M30. No Qualcomm-specific hardware support
is included. No physical testing, flashing, rebooting, recovery, partition or
image access, physical BOOT access, pushing, or publishing.

## Exact pins

- **Apple XNU:** `https://github.com/apple-oss-distributions/xnu.git`
- **XNU tag:** `xnu-12377.121.6`
- **XNU commit:** `ac9718fb1af618d5ce8678d0dc6e8a58f252216f`
- **XNU version:** `12377.121.6`; matching **HakiOS XNU `12377.121.6`**
- **HakiOS:** `https://github.com/oosexgang/hakios-xnu-kernel.git`
- **HakiOS commit:** `e72c3edd61e1fde30a1588fabdfb6c00b97b861e`
- **Preserved original:** `old-main/`, commit
  `e5f4147dfc993f5395515e1c8940e3bc7f2fb17f`; original XNU `xnu-8796.141.3`
  commit `1b191cb58250d0705d8a51287127505aa4bc0789`, read-only
- **M30 target:** Samsung Galaxy M30 SM-M305F, `m30lte`, Exynos 7904 / S5E7904,
  ARM64

## Source + patch verification

### Untouched pinned HakiOS `kernel/verify.sh`

Command: `kernel/verify.sh` on disposable committed HakiOS source.

**FAIL (exit 1).** Reassembly + export returns; output differs in
`kernel/patches/0003-iokit.patch`. Regenerated hunk headers gain section labels:

- `@@ -564,7 +564,18 @@` → `@@ -564,7 +564,18 @@ static uint32_t gDarkWakeFlags = kDarkWakeFlagPromotionEarly;`
- `@@ -1762,6 +1773,13 @@` → `@@ -1762,6 +1773,13 @@ IOPMrootDomain::start( IOService * nub )`
- `@@ -7809,7 +7827,7 @@` → `@@ -7809,7 +7827,7 @@ IOPMrootDomain::checkSystemSleepAllowed( IOOptionBits options,`

Source lines shown are unchanged; no patch was silently edited. Message:
`kernel/patches/0003-iokit.patch is not what an export of the assembled tree gives; assemble, then export`.

### `m30lte` generated-table checks

On disposable full HakiOS + `m30lte` package at
`arch/arm64/boot/dts/m30lte`, with `features = <>;`, `name = "m30lte"`,
`description = "Samsung Galaxy M30 SM-M305F"`, `soc = "s5e7904"`, and no M30
hardware nodes:

- `python3 tools/boards.py check`: **PASS** (`3 boards, 3 SoCs: ok` in that
  disposable repo; pinned repo itself has `redmi-note-10-je`, `qemu-virt`).
- `python3 tools/boards.py show m30lte`: **PASS**, disabled features + no
  invented hardware.
- `python3 tools/boards.py gen`: **PASS**, tables generated + removed in scratch.
- Final `m30lte` skeleton is **not** itself a patched/installed HakiOS tree.

### `dtc` diagnostic (not a substitute for `boards.py check`)

- `dtc -f -I dts -O dtb` on `board.dts` + `soc.dtsi`: forced output + syntax
  check passed, with output name-consistency diagnostics.
- Strict standalone `dtc` check rejects root `name` property value vs root node
  name; HakiOS `boards.py check` on the same files passes. No hardware value
  added to satisfy `dtc`.
- `board.dts` + `soc.dtsi` contain no `reg`, `compatible`, `interrupts`,
  `clocks`, `pinctrl`, `memory`, `memory-region`, or `status = "okay"`; no
  inherited Qualcomm/MediaTek/A5XELTE/HEROLTE/SWEET/SM7325/BCM2837 value.

## Syntax validation

Command: `kernel/syntax-check.sh`, pinned HakiOS `xnu-12377.121.6`.

**FAIL (exit 1); 1 of 103 files failed.** Source `osfmk/arm64/vm_bsd.c`; errors:

```text
osfmk/arm64/vm_bsd.c:18:26: error: incomplete definition of type 'struct thread'
osfmk/arm64/vm_bsd.c:18:38: error: use of undeclared identifier 'TH_OPT_VMPRIV'
osfmk/arm64/vm_bsd.c:27:23: error: incomplete definition of type 'struct task'
```

Apple XNU contains `TH_OPT_VMPRIV`, `current_thread()`, `current_task()`, `options`,
and `task_shared_region_slide`; standalone HakiOS check still reports those
errors. No source change or workaround was made. `shellcheck` was not installed;
HakiOS lint reported only shell/Python syntax checks.

## Host tests

Command: `make check`, pinned HakiOS `xnu-12377.121.6`; environment `TMPDIR`
and `PYTHONDONTWRITEBYTECODE` set; no phone / no Apple files.

**FAIL (exit 2); not all checks ran.** `lint`, `boards-check`, `kconfig-check`,
`docs-check`, and output shown do not prove total success. Full `boards_test`
re-run isolates one failure in `test_the_repository_names_no_phone`:

```text
FAIL: test_the_repository_names_no_phone
Expected directory names under arch/arm64/boot/dts/:
  ['README.md', '_template', 'qemu-virt']
Actual:
  ['README.md', '_template', 'qemu-virt', 'redmi-note-10-je']
Ran 86 tests; FAILED (failures=1)
```

`redmi-note-10-je` **is tracked upstream at pinned HakiOS commit**; files
`arch/arm64/boot/dts/redmi-note-10-je/{board.dts,soc.dtsi,README.md}` exist in
clean `references/hakios-xnu-kernel`. The test contradicts pinned repository
content. Many individual tests printed `ok`, `0 failed`, `PASS`, or `OK`, but
those are not total `make check` success. Failed/partial scratch was not used to
relabel the check. No test was patched. `qemu-aarch64` + `aarch64-linux-gnu-gcc`
were not installed; optional checks can be left out, not called passed.

## Kernel compilation

Command (disposable `.baseline`, Linux, clang/LLVM 23.1.5, iPhoneOS16.5 SDK):

```sh
DARWIN_SDK=.../iPhoneOS16.5.sdk \
TOOLCHAIN=llvm XNU_CLANG_DIR=/usr/bin \
XNU_SRC=.../xnu XNUDEPS=.../xnu-deps \
MACHINE_CONFIG=BCM2837 \
./kernel/build.sh
```

**PASS (exit 0).** Kernel output `mach.development.bcm2837`; final message:

```text
built kernel at .../mach.development.bcm2837
build.sh: kernel: .../mach.development.bcm2837 (18441664 bytes), linked with llvm's tools
```

Kernel symlink `BUILD/obj/mach.development.bcm2837` points to
`DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837`. **Compilation only; not
proof of M30 support, physical boot, or correct physical `ld64` layout.** The
script’s `TOOLCHAIN=llvm` notice says LLVM layout is a check, not a phone
kernel; physical `ld64` was not available. Non-fatal warnings observed: `awk`
escape-sequence warnings, `egrep` obsolescence, make jobserver note; `SYMSETPLIST`
unsupported lines + `kextsymboltool` notes are output, not test failures.
**No C portion failed.** This is not claim `kernel/syntax-check.sh` passed.
No Qualcomm removal + rebuild of a minimal `m30lte`-only kernel was done.

## QEMU tests

Built `BCM2837` QEMU kernel + `QEMU_FIRMWARE=/usr/share/edk2/aarch64/QEMU_EFI.fd`.
No M30 `m30lte` package is used by QEMU. **These are HakiOS `qemu-virt`
tests, not M30 tests.** No physical test.

### `make qemu` / `qemu_boot_test`

Command: `make qemu KERNEL=...`; output `make: *** [Makefile:177: qemu] Error 1`.
`make` stopped before `qemu_post_test` + `qemu_smp_test`; they were run
separately.

**`qemu_boot_test`: FAIL; `108 ok`, `2 FAIL`, `no panic`.** Failed checks:

1. `its second processor joins it` — expected `2 processors running`.
   `hw.ncpu` separately answered `2`, but all SMP checks did not pass.
2. `its sound device plays a tone of 440 Hz, through the virtio sound driver` —
   `tone_in_wav.py` rejected tone output. No audio hardware conclusion for M30.

Boot reached Darwin `12377.121.6`, QEMU `qemu-virt`, launchd pid 1, shell,
network, APFS/ramfs, input + display checks listed in output; not overall PASS.
Other boot checks printed `ok`; `no panic`. QEMU `hw.ncpu=2`, `kern.ostype=Darwin`.
Framebuffer output test on QEMU `BGRA`, not M30 scanout.

### `qemu_post_test`

**PASS (exit 0): `qemu_post_test: 34 of the kernel's tests, 1483 checks passed,
0 failed`; `ok the kernel's own tests pass, and the first process starts after
them`.** Separate from `qemu_boot_test` + `qemu_smp_test`, not overall `make qemu`.

### `qemu_smp_test`

**FAIL (exit 1); `8 ok`, `2 FAIL`; `ok no panic`.** Failed checks:

1. `all four processors start and run` — expected `all started: 4 processors running`.
   Although kernel reports `hw.ncpu=4`, `hw.activecpu=4`, not every required SMP
   check passed. **Root cause not proven.**
2. `on one processor: it starts, and programs are told one` — expected
   `all started: 1 processor running`, `hw.ncpu=1`. **Root cause not proven.**

Passed checks include four-processor `threads`, `locks`, byte-locks, FIFO, mask,
dir-walk, watch, mapping, datagram, fsize, directory/file/vnode/kqueue tests,
plus one-processor `threads`, `locks`, no panic. Host `nproc=2`; test says
four-processor *speed* was not judged when host has fewer than four, not that
all processor-start checks were skipped. Overall QEMU **FAIL**.

## Remaining blockers + unknown M30 hardware facts

1. Pinned HakiOS `make check`, `kernel/verify`, `kernel/syntax-check`, and full
   QEMU are not clean at pinned commit / environment; exact failures above.
2. Final Qualcomm-free trimmed `new-m30` build + test tree not created; full
   HakiOS `.baseline` test does not prove Qualcomm removal + M30 integration.
3. No M30 board integration, no M30-specific patches, no M30 kernel build,
   no matching Darwin `12377.121.6` iOS userland / rootfs, no loader M30
   `boot_args` + Apple Device Tree handoff, no M30 image + packaging.
4. **No GIC, PSCI, secondary CPU startup, eMMC, framebuffer, touchscreen, ALIVE,
   memory, or other M30 hardware implemented.** `features = <>;`.
5. Authoritative M30 evidence still needed + classified in `m30lte/HARDWARE.md`.
   Unknown includes GIC version + registers + INTIDs + secure-world setup;
   PSCI `smc`/`hvc` + CPU `MPIDR` + topology + reset + power + cluster state;
   boot CPU + `boot_args` + loader + `/chosen/darwin-board`; physical + reserved
   memory map; paging + cache + handoff; framebuffer address + reservation +
   geometry + pixel format + stride + cache + scanout + panel + output path;
   eMMC controller + address + registers + clocks + pads + DMA + GPT + partition +
   rootfs + authentication; ALIVE + keys + pinmux + interrupts + keycodes;
   touchscreen + other M30 hardware; Samsung secure boot + recovery + bootloader
   contract; matching Darwin userland + signatures + trust + entitlements.
   `UNVERIFIED` facts in `old-main` are not promoted to `VERIFIED`.
6. No claim Apple logo / XNU / hardware / M30 works; no cause for original
   Apple-logo boot stall is established.
7. `UNKNOWN`, `UNVERIFIED`, `VERIFIED` ledger contains no invented values.
   Nothing is enabled without authoritative evidence + tests.

## Next implementation step (not started)

1. Review this verification report + actual logs before Phase 4 changes.
2. Reproduce pinned checks in a clean `git clone` with `kernel/verify.sh --from`
   matching XNU `xnu-12377.121.6`, full `.tracked-files`, correct SDK + LLVM
   tools; resolve or report `0003-iokit.patch`, `vm_bsd.c`, `make check`, QEMU
   SMP + sound + SMP + sound results without silently editing upstream.
3. Build a **minimal Qualcomm-free** `m30lte` XNU patch + board series, only
   after verified Samsung M30 device tree + vendor kernel + bootloader + hardware
   evidence; run `kernel/verify`, `kernel/syntax-check`, `kernel/build`, host +
   QEMU tests, preserving hardware-disabled first milestone.
4. Only after those checks + review, consider individual GIC, PSCI, memory,
   framebuffer, eMMC, touchscreen, or other M30 hardware drivers; matching
   Darwin userspace + image prepare separately. **Do not start Phase 5.**
