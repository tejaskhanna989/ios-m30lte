# M30 BOOT-Partition Image (Experimental, Unsigned)

Packaging of the CI-built M30 U-Boot as an Android boot image for the stock
**BOOT** partition (`mmcblk0p12`). Nothing here writes to any partition;
flashing is out of scope and unauthorized in this workstream.

## What is produced

`uboot-m30lte/scripts/make-m30-bootimg.py` — an original, dependency-free
packager written for this port (own HKUB builder, own FDT parser/serializer;
no shared packager import, no reference image) — run in `m30-uboot-ci.yml`
after the reproducible build, emits `u-boot-m30lte-boot.img`:

- Android boot image **header v1**, page size **2048** (S-Boot's exact
  expected version is UNVERIFIED — `SBOOT_IMAGE_FORMAT` remains UNKNOWN in
  the manifest).
- `kernel_addr = 0x80008000`, `ramdisk_addr = 0x81000000`, `second_addr = 0x80F00000`,
  `tags_addr = 0x80000100`: standard mkbootimg offsets from the vendor-DTS
  DRAM base `0x80000000`. These are conventions, **not** verified S-Boot
  contract values (prior `0xffffff80*` values in this repo were ASCII string
  artifacts and are retracted).
- Kernel payload: CI-built `u-boot.bin` (AArch64 Linux image, `ARMd` header
  verified) with the M30 DTB appended (Samsung Image+dtb convention). No
  gzip: the U-Boot image has no decompressor stub.
- DTB handoff (from pinned upstream U-Boot source): entry saves `x0` as the
  previous-bootloader FDT address (`save_boot_params`/`get_prev_bl_fdt_addr`),
  falls back to it when no internal FDT is present, parses DRAM banks from
  `/memory`, timer rate from the timer node, and reads
  `/chosen/linux,initrd-start`. The packager therefore patches the packaged
  DTB copy's `/chosen` with `bootargs` (`console=ttySAC2` default) and the
  exact `linux,initrd-start/end` range matching the header ramdisk fields,
  and mirrors bootargs into the header cmdline. Whether S-Boot actually
  enters with `x0` = appended-DTB address (Linux Image protocol) remains
  **UNVERIFIED**.
- Ramdisk: HKUB container with a single `env` entry (non-zero size), no
  loader/payload.
- `id` field: SHA-1 over kernel/ramdisk/second + lengths + dtbo size.

Automated checks (packager self-verify + `tests/test_m30_bootimg.py` +
CI `sha256sum -c`): magic, page size, header version/size field, ARMd at
kernel offset, DTB FDT magic and totalsize==file size at the appended
offset, page alignment of sections and total size, optional
`--boot-partition-size` capacity check. **BOOT partition capacity is UNKNOWN**
(no PIT-derived evidence in repo; do not read/write PIT to obtain it), so the
capacity check is skipped unless explicitly supplied.

## Signature compatibility result: NOT VERIFIED — presumed rejected

The real S-Boot (SHA-256 `f5b56d12…`, analyzed in CI) contains
signature verification (`Verify_Signature_With_Signingtype`,
`pit_check_signature`,
`pit_check_system_signature`) and TIMA/SEAndroid strings
(`[TIMA trusted boot]: SEAndroid MAGIC failure (boot.img)`,
`Set invalid sign flag`). Those strings have no direct code xrefs in the
exported evidence (runtime string-pool access), and no evidence shows an
unsigned custom `boot.img` is accepted. Samsung signing uses proprietary
keys we do not possess and cannot reproduce.

Therefore: **this boot image is UNSIGNED and EXPERIMENTAL. It is not
flash-ready and must not be presented as S-Boot-acceptable.** The packager
prints this warning on every run and CI uploads it under an
`experimental-unsigned` artifact name. Whether S-Boot merely flags
(`Set invalid sign flag`) or hard-rejects cannot be determined offline; do
not test by flashing.

## Startup determination (from pinned upstream source + real-binary evidence)

- **Entry state**: ARM64 `start.S` accepts EL3/EL2/EL1, little-endian, MMU/caches
  off (its documented initial state), sets vector bases per EL, enables FP/SIMD,
  writes `CNTFRQ_EL0` only at the highest EL. `save_boot_params(x0)` runs first
  and preserves the DTB pointer in `x0`. This matches the ARM64 Linux Image
  entry protocol S-Boot must use for its own kernel — compatible *if* S-Boot
  follows it (unverified for our payload; `ENTRY_EL_CACHE_STATE` stays UNKNOWN).
- **DRAM**: previous stage must have initialized DRAM (`SKIP_LOWLEVEL_INIT`).
  Banks are parsed at runtime from the DTB `/memory` nodes (vendor banks
  `0x80000000+0x3DA00000`, `0xC0000000+0x40000000`); U-Boot runs from the
  largest bank and LMB-reserves its staging buffers, so no fixed text/load
  address is assumed. Vendor reserved regions (framebuffer `0xEC000000`
  size `0x1400000`, modem/CP/GNSS/security/audio) are recorded in the
  manifest with **no implementation tokens**, so they are not encoded in the
  DTS yet — relocation targets the largest bank top, clear of the
  framebuffer region, but `DRAM_POST_SBOOT_MAP`/`PAYLOAD_NON_OVERLAP` remain
  UNKNOWN.
- **UART2**: `serial_2@13820000` okay in vendor DTS; pinmux `gpq0-3/gpq0-4`
  function 2 implemented source-level in `m30lte_pinctrl.c`. The UART source
  clock (CMU_PERI divider) has **no implementation-safe evidence** (clock
  controller record has no tokens); debug-UART clock therefore remains the
  declared 26 MHz oscillator value and the physical baud rate is UNVERIFIED.
  `CNTFRQ_EL0_RUNTIME` likewise remains UNKNOWN (timer rate is taken from the
  DTB timer node by `timer_init`).
- **Signature/loading**: no direct code references to the parser/signature
  strings exist in the real binary (runtime string-pool access; function-name
  table strings `Verify_Signature_With_Signingtype`, `pit_check_signature`,
  etc. are present). Acceptance of unsigned BOOT images remains UNPROVEN.

## Hardware attempt #1: FAILED (2026-12-11)

The v1 image (`aed3f39f…`, flashed by the owner to BOOT from TWRP) produced
**no observable boot change**: Samsung logo followed by the charging
circle/flash screen, with or without charger. Assessment against evidence:

- **Signature rejection (primary suspect)**: unsigned image vs. S-Boot's
  signature verification path (function-name table + TIMA/SEAndroid strings
  in the real binary). Logo → reject → LPM charger screen matches this.
- **Format mismatch (contributing suspect)**: our v1 layout (appended DTB)
  may not match what this S-Boot's parser expects. The packager now also
  implements **header v2** (DTB as its own section with `dtb_size`/`dtb_addr`,
  the Android 10+ layout) — CI run `48809963190` produced
  `u-boot-m30lte-boot.img` SHA-256 `c6230542…` (571,392 bytes). This is a
  *candidate* correction, not a proven fix: no stock M30 `boot.img` sample
  is available offline to confirm the expected version/page/trailer.
- **Entry not reached or crashed silently**: CI evidence now exports
  kernel-start candidates (printf-like target identified at file offset
  `0x69a78`, 1,994 calls; `FUN_0206c8a0` boot-reason dispatch resolved).
  None of the exported candidates is proven to be the kernel-entry jump;
  `Starting kernel at 0x%x…` has no direct reference (string-pool access),
  so entry register setup remains unproven.
- **No observable diagnostics channel**: U-Boot debug UART is compiled in
  but no UART access was available during the attempt; display output does
  not exist in this port. A silent hang before UART init and a clean
  S-Boot rejection are indistinguishable from the screen alone.

**Do not flash again** until (a) a stock M30 `boot.img` sample (owner-provided
file, not created by us) confirms header version/page/trailer format, or
(b) the signature acceptance path is resolved. BOOT currently holds an
unsigned experimental image; restore stock BOOT via TWRP with a stock image
when available. No BOOT backup was created in this workstream.

## Remaining blockers (exact)

1. Signature acceptance of unsigned images: UNPROVEN (presumed rejected).
2. S-Boot header-version/page-size/address contract: UNVERIFIED
   (`SBOOT_IMAGE_FORMAT`, `UBOOT_ENTRY_ADDRESS` UNKNOWN).
3. Entry convention mismatch risk: U-Boot board glue expects previous-BL
   FDT; a kernel-style jump may present DTB in `x0` instead.
4. BOOT partition capacity: UNKNOWN.
5. No device/flashing authorized or attempted in this environment.
