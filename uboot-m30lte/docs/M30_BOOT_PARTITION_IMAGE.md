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

## Remaining blockers (exact)

1. Signature acceptance of unsigned images: UNPROVEN (presumed rejected).
2. S-Boot header-version/page-size/address contract: UNVERIFIED
   (`SBOOT_IMAGE_FORMAT`, `UBOOT_ENTRY_ADDRESS` UNKNOWN).
3. Entry convention mismatch risk: U-Boot board glue expects previous-BL
   FDT; a kernel-style jump may present DTB in `x0` instead.
4. BOOT partition capacity: UNKNOWN.
5. No device/flashing authorized or attempted in this environment.
