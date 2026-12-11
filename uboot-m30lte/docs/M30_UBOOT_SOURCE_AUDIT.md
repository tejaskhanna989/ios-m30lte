# M30 U-Boot Source Audit

Date: 2026-12-11. Scope: the complete `uboot-m30lte/` tree (board glue, DTS,
defconfig, shared HakiOS integration, patch, build scripts, CI, tests, docs).
Validation is GitHub Actions only (`m30-uboot-ci.yml`); nothing here was
built or tested locally, and nothing is claimed to run on hardware.

## Verification levels used in this document

- **Source-level**: code/config/DTS exists and compiles in CI.
- **CI-verified**: the host unit suite and the reproducible AArch64 build pass
  on a GitHub-hosted runner.
- **Hardware-unverified**: no device was connected; no runtime behaviour is
  asserted for any subsystem.

## Findings and dispositions

### F1 — Build never validated on push (fixed)
`uboot-m30lte-release.yml` only ran on manual dispatch or version tags, so
`main` changes were never compiled by CI. Two real compile errors survived
because of this (F2, F3). Added `.github/workflows/m30-uboot-ci.yml`:
push/PR-triggered, read-only, host checks + full unit suite + reproducible
AArch64 build with artifact upload. **CI-verified** (run 48774753339).

### F2 — Invalid command identifier (fixed)
`U_BOOT_CMD(m30lte-ram-boot, …)` token-pastes the name into a symbol, which
is invalid C. Renamed to `m30lte_ram_boot` (registration, log prefixes, and
the `fastboot_bootcmd` default in `m30lte.c`). **CI-verified** by the build.

### F3 — Wrong fixed-width type header under U-Boot (fixed)
`m30lte_image_check.h` included U-Boot's dummy `<stdint.h>`, which does not
provide `uint8_t/uint32_t/uint64_t` in this build. Now uses the same
`__UBOOT__` conditional include as `m30lte_ram_boot.h`.

### F4 — Duplicate enum definition (fixed)
`m30lte_image_check.c` defined `enum m30lte_sboot_format` locally while the
header defined it too; the two would silently diverge once a VERIFIED format
is added. The `.c` now includes its header and the enum is defined once.

### F5 — Pinctrl pin matching allowed duplicates (fixed)
`m30lte_pins_match()` checked only that every actual pin exists in the
expected set, so `"gpq0-3", "gpq0-3"` satisfied a 2-pin expectation that also
required `gpq0-4`. Matching now requires a bijection (each expected pin
exactly once, no duplicates).

### F6 — Pinmux helper overflow (fixed)
`m30lte_pinmux_set_field()` computed `pin * width` before range-checking;
a huge `pin` could wrap the shift. The multiplication is now guarded, and
edge cases (width 0/31/32, top nibble, wrap) are host-tested.

### F7 — RAM range check gaps (fixed)
`m30lte_ram_range_check()` now rejects unaligned staging addresses (the
staging paths only ever produce aligned addresses, so an unaligned env value
did not come from them), and the bank-end test is `>=` instead of `>`.
Overflow (`address + size` wrap), undersized, and past-buffer inputs were
already rejected and remain covered by host-compiled tests.

### F8 — Shared `hakios` `known_size()` trusted its header (fixed)
`known_size()` in `shared/u-boot/files/cmd/hakios.c` used `header_size` and
`offset + size` (32-bit) without the sanity checks `take_container()` applies.
It now mirrors those checks and does entry-end math in 64 bits. This is
shared HakiOS code used by other boards; the change only rejects containers
that `take_container()` would reject anyway.

### F9 — `pack.py` accepted truncated/invalid inputs (fixed)
The payload path was missing from the missing-file check, a truncated XNUP
(declared size beyond EOF) packed silently, and the DTB was never checked
for FDT magic. All three are now rejected with clean errors; HKUB 32-bit
offset limits are checked too. Host tests drive the real CLI.

### F10 — USB/PHY nodes enabled while every PHY op fails closed (fixed)
The DTS marked `usb@13600000` and `phy@135D0000` `status = "okay"` while
`m30lte_usb_phy.c` returns `-EOPNOTSUPP` for init/exit/reset/power. Both
nodes are now `status = "disabled"` (inventory retained source-level), and
`m30_board.check_dts()` enforces that. USB gadget/Fastboot remains
non-functional by design until a VERIFIED Exynos7904 PHY exists.

### F11 — Dead fail-closed stubs kept, now documented as such
`m30lte_image_check.c` (format/entry/policy always reject) and
`m30lte_reset.c` (no `.of_match`, every op `-EOPNOTSUPP`) are unreachable in
normal operation. They are kept deliberately: they encode the evidence gate
in C form and must stay rejecting until the manifest promotes the matching
records. They prove nothing about hardware.

### F12 — Misleading hardware-readiness document (rewritten)
`M30_UBOOT_HARDWARE_READINESS.md` claimed items that do not exist in the
tree: a `samsung,exynos7885-clock` node at `0x12060000`, "20+ verified
pinmux groups", a `m30lte_lmb_reserve()` function, `CONFIG_USB_GADGET` unset
for M30 (it is set), and a ramdisk contract at `0xffffff80fa000000` (the
string-artifact address corrected in the S-Boot forensics). The document was
rewritten from the actual DTS/defconfig/manifest, and a regression test now
rejects those strings.

### F13 — Fastboot `reboot-*` dispatchers set to NULL (noted, needs upstream check)
`0001-m30lte-board.patch` NULLs the BCB-writing reboot dispatchers. Whether
the pinned U-Boot `fb_command.c` handles a NULL dispatch cleanly (error
reply vs. oops) cannot be confirmed without the pinned source's runtime
behaviour; it compiles, and the commands must never write BCB. Treat as
"fails, possibly noisily" — never as a working reboot path. Verifying this
needs the pinned `fb_command.c` source review, not hardware.

### F14 — Image-provided environment can override `fastboot_bootcmd` (noted)
`board_late_init()` only sets `fastboot_bootcmd` when unset. A staged HKUB
`env` entry is imported by `hakios load` afterwards and could replace it.
The image being booted is already arbitrary RAM code by that point, and no
flash/write command is compiled in, so the blast radius is limited to
choosing a different RAM-only handler. Recorded in
`M30_UBOOT_FASTBOOT_SAFETY.md`; not changed, as the env entry is a documented
HakiOS feature other boards rely on.

### F15 — `pack.py` `BASE = 0x10000000` is a shared design constant (noted)
`boot_image()` targets the generic HakiOS Android-image layout. It is not an
M30-verified S-Boot contract (`SBOOT_IMAGE_FORMAT` remains UNKNOWN) and the
M30 build script does not use `pack.py` (it ships `u-boot.bin` only). Do not
present packed images as S-Boot-acceptable.

### F16 — eMMC and serial nodes remain `status = "okay"` (kept, narrowed claim)
Unlike USB, eMMC has evidence-backed timing transcription and an implemented
pinctrl path, and the serial node has a binding plus the documented
unverified `get_uart_clk()` (oscillator frequency, explicitly "NOT a measured
UART source clock"). Both are kept enabled source-level, but neither may be
described as working: clocks/supplies for eMMC are absent and the UART clock
is unverified. See `M30_UBOOT_HARDWARE_READINESS.md`.

## What was not changed

- Evidence manifest and the nine UNKNOWN records (all still `null`).
- S-Boot Ghidra workflows and hash gates.
- `origin/old-main`; unrelated working-tree files were preserved (the port
  files themselves were the audited subject and are now committed).
- No storage-write, flash, clock, reset, regulator, or memory-map values
  were added or enabled.
