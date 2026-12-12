# M30 Direct XNU Boot (No U-Boot) — Shim Design & Handoff Contract

Goal: boot our own HakiOS XNU kernel **directly** from Samsung S-Boot on
SM-M305F (`m30lte`, Exynos 7904), with no bootloader in between. This
document records the audited entry contract, the shim design, and what
remains unknown. The U-Boot port (`uboot-m30lte/`) is preserved intact
and secondary; it is not on this path.

## 1. Existing XNU work audited

- **Base**: Apple `xnu-12377.121.6` (commit `ac9718fb…`), pinned in
  `kernel/UPSTREAM`; assembled by `kernel/assemble.sh` (release + the
  repo's `overlay/` + ordered `patches/`). Plain arm64, no PAC,
  `MACHINE=BCM2837`, `DEVELOPMENT` — one kernel for all boards; the board
  is identified at runtime from `/chosen/darwin-board`.
- **Old tree not used**: the repo-root `xnu/` directory is the old
  apply.sh tree (xnu-8796 era); the direct-boot CI assembles a fresh
  tree in `/tmp` and never touches it.
- **Kernel output**: Mach-O kernelcache (`mach.development.bcm2837`),
  loaded by the HakiOS loader from an XNUP payload entry named `kernel`
  (see §2). Entry point comes from the `LC_UNIXTHREAD` load command.
- **M30 board state**: `m30lte/` is a disabled skeleton (`features = <>`,
  no drivers). No M30 driver is registered; board table generation in CI
  sees only `qemu-virt` (phone packages are gitignored by design), hence
  the weak-stub link fix in `drivers/board/drivers.c`.

## 2. Entry contract (proven from loader + XNU sources)

From `arch/arm64/boot/src/{payload.c,return.c,run.c,devicetree.c,xnu.h}`
(the working HakiOS loader, used inverted as the spec):

- **Payload**: XNUP container (`{magic "XNUP", size}`, entries
  `{name[16], size}` + data padded to 16, empty-name terminator) carrying
  `kernel` (Mach-O), optional `ramdisk`, `cmdline`, `adt`, `memsize`,
  `physical` entries.
- **Kernel validation**: Mach-O magic, load-command bounds, segment
  file/vmem bounds, `LC_UNIXTHREAD` pc inside segments, lowest segment
  at/above `KERNEL_VIRT_BASE + 0x3000000` (`0xFFFFFFF004000000 + 48MB`).
- **Placement**: `slide = physBase - KERNEL_VIRT_BASE`; each
  `LC_SEGMENT_64` copied to `vmaddr + slide` (zero-fill to `vmsize`);
  ramdisk (root) after kernel, DTB after ramdisk, `boot_args` after DTB;
  `topOfKernelData` covers all of it; panic log = last 1 MiB of window.
- **boot_args** (revision/version 2, `BOOT_LINE_LENGTH=1024`):
  `virtBase=0xFFFFFFF004000000`, `physBase`, `memSize`/`memSizeActual` =
  window − 1 MiB (or payload `memsize` when the physical-handoff checks
  pass), `topOfKernelData`, zeroed `video` (no framebuffer yet),
  `machineType=0`, `deviceTreeP = dt_pa − slide`, `deviceTreeLength`,
  `commandLine` (loader prepends `debug=0x8 serial=3 cpus=1 ` on the
  physical path when UART exists; payload cmdline follows; `rd=md0`/
  `cpus=1` NOT added on physical handoff).
- **ADT**: Apple-format tree built by the loader (`dt_writer`:
  node = u32 counts, prop = name[32] + u32 len + value padded to 4).
  On the physical path the payload may carry a prebuilt `adt` entry
  verbatim (the old M30LTXNU chain's approach); otherwise the loader
  builds one from the live FDT.
- **Jump**: `x0 = boot_args PA`, `br entry_pa` (`entry_va + slide`).
  Physical handoff leaves MMU/caches **as found** (the old bootloader's
  state); the UEFI handoff turns MMU+caches off first. Kernel entry
  therefore tolerates both, but S-Boot's actual state at jump is UNKNOWN.
- **Return path** (for completeness): kernel returns via
  `loader_return_stub` with log PA/len/reason in x0–x2. The shim has no
  return consumer yet; a kernel return will fault/hang by design in
  this first milestone.

## 3. Shim design (`m30lte/shim/`)

Freestanding, no U-Boot/UEFI/Linux conventions borrowed:

- `entry.S`: ARM64 Image layout at `0x10008000` (code0 branch, `ARMd`
  magic at `0x38`, entry stub at `0x40`); saves `x0` (DTB), installs a
  private static stack (SP is undefined at kernel entry), calls C.
  Primary-CPU behaviour is the loader's responsibility thereafter.
- `loader.c`:
  - UART2 MMIO console (Exynos S5P register layout + divisor math from
    upstream `serial_s5p.c`; source clock = declared 26 MHz, UNVERIFIED
    for UART2) and ramoops dmesg-slot logging (device-verified region
    `0x92400000+0x8000`, slot `+0x4000`) for pre-UART persistence.
  - Minimal FDT walk over the S-Boot-passed DTB: first `/memory` bank,
    `/chosen/linux,initrd-start/end` (falls back to the packager's fixed
    ramdisk address `0x11000000`).
  - HKUB → XNUP walk; bounds-checked Mach-O validation; segment copy to
    `vmaddr + slide` with `physBase` = 32 MiB-aligned first DTB bank;
    `boot_args` fill exactly per §2; ADT = payload `adt` entry if present,
    else minimal built-in tree (`/chosen` with boot-args/random-seed/
    darwin-board=`m30lte`, `/arm-io`, `/cpus/cpu@0`).
  - Cache-clean the copied code range, `ic iallu`, then physical handoff:
    `daifset`, `x0 = boot_args PA`, `br entry_pa`.
- Failures at every stage log to UART + ramoops and hang (no silent
  fallback), so a serial/ramoops capture distinguishes shim stages.

## 4. Samsung format compatibility (from stock decode)

The shim image is packaged with the decoded stock layout (see
`M30_SBOOT_BOOT_FLOW.md` §3/§9): base `0x10000000` addresses, DTBH
section (1 entry), no fabricated signature segment/trailer. S-Boot
acceptance of an unsigned BOOT image remains **unproven** (three failed
U-Boot attempts; signature segment is cryptographic and cannot be
legitimately produced). The direct-XNU image inherits exactly this
blocker — the shim changes *what* runs if jumped to, not whether
S-Boot jumps. **No flashing is part of this milestone.**

## 5. CI (`m30-xnu-shim-ci.yml`)

- `shim-and-tests` (ubuntu): builds the shim with
  `aarch64-linux-gnu-gcc -ffreestanding`, asserts ARM64 Image header,
  runs the full host test suite (packager, segment analyzer, pstore).
- `kernel` (macos-15): `kernel/build.sh` (Xcode iPhoneOS SDK; the Linux
  path needs a non-redistributable theos SDK) with `KCONFIG_FRAGMENTS=qemu`
  (phone packages are gitignored; weak fallback stubs in
  `drivers/board/drivers.c` close the link without local packages).
- `package`: XNUP-wrap the kernelcache, package shim+XNU as a
  Samsung-format BOOT image via `make-m30-bootimg.py --format samsung
  --xnu-payload`, verify + hash, upload artifact.

## 6. Remaining blockers / next milestone

1. **S-Boot acceptance (signature)** — unchanged from U-Boot attempts;
   the segment is cryptographic and we will not forge it. This is the
   gate for any hardware test.
2. **ADT completeness** — minimal built-in ADT may be insufficient for
   pexpert (interrupts, timers, CPU topology are UNKNOWN for 7904);
   a payload-carried ADT converted from the stock DTB is the planned
   upgrade path (loader's FDT→ADT conversion, offline).
3. **Entry state** — EL/MMU/cache state S-Boot leaves at jump is
   UNKNOWN; shim is written for the Linux-protocol assumption
   (MMU off, EL2) and logs EL/x0 to ramoops on entry.
4. **UART clock** — divisor assumes 26 MHz source; actual UART2 clock
   unverified (no implementation-safe evidence).
5. **Rootfs** — no root image in the payload yet; kernel is expected to
   reach "waiting for root" at best in a first test.

**Next milestone:** one controlled BOOT-only test of the CI
direct-XNU image *if and when* the signature question resolves — with
the same pre-registered interpretation: UART/pstore output proves entry;
static logo remains inconclusive without direct evidence.
