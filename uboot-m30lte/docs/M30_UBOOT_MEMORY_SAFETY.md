# M30 U-Boot Memory and Image Safety

Source-level audit of address/range handling. Everything below is
**CI-verified at host level** (compiled harnesses + structural tests) or
**source-level only**; nothing is hardware-verified.

## DRAM layout as declared (not as measured)

The DTS declares two banks transcribed from the exact-model vendor source:
`0x80000000` size `0x3DA00000`, and `0xC0000000` size `0x40000000`.
`DRAM_POST_SBOOT_MAP` is UNKNOWN: the runtime map after S-Boot (usable top,
reservations, framebuffer/CP/security carve-outs actually honoured by the
previous stage) is not established, so no RAM placement may be treated as
safe on hardware. `m30_board.check_memory_layout()` only proves the declared
banks are non-overlapping and contain the HakiOS payload window
(`PAYLOAD_BASE 0xF0000000`, max `64 MiB - 1 MiB`) without overlapping the
source-level framebuffer reservation. That is a consistency check of
design constants, not a hardware memory map.

## LMB usage

- `m30lte.c board_late_init()` LMB-allocates a 64 MiB staging buffer
  (2 MiB alignment) for the HakiOS payload and publishes it as
  `m30lte_payload_addr_r`/`m30lte_payload_size_r`. If allocation fails it
  prints a message and continues without publishing — boot paths then have
  no valid staging address and must fail (the HakiOS loader path additionally
  reserves `PAYLOAD_BASE` in its own DTS/LMB handling).
- The generic exynos-mobile board allocates the Fastboot receive buffer via
  LMB and sets `fastboot_addr_r`; `CONFIG_FASTBOOT_BUF_ADDR=0x0` in the
  defconfig is only a Kconfig placeholder and must stay zero (the runtime
  LMB address replaces it). A test pins this.
- `hakios take_loader()` LMB-allocates the UEFI loader image; `take_payload()`
  copies to `PAYLOAD_BASE` and flushes the cache range. The `lmb_alloc_mem`
  result there is intentionally ignored in shared code (see its comment):
  the range is reserved in the HakiOS DTS, so success means "already
  reserved by design", failure means "nothing else took it either". On M30
  this still depends on the UNKNOWN post-S-Boot map.

## Range checks (`m30lte_ram_boot.c`, host-tested)

`m30lte_ram_range_check(address, size, buffer_size)` rejects, in order:
address 0; unaligned address (audit F7 — staging paths only produce aligned
addresses); size < 4 (smallest magic); size > buffer; `address + size`
64-bit wrap. `m30lte_ram_banks_check()` additionally requires the whole
range to fit inside one declared bank (offset arithmetic is wrap-safe given
the earlier checks). The Fastboot dispatch
(`m30lte_ram_boot_cmd.c`) applies both checks against
`CONFIG_FASTBOOT_BUF_SIZE` and the runtime `bi_dram` banks before reading
the magic, and reads magic only via `map_sysmem` after containment passes.
Host-compiled tests cover: exact-fit bank end, one-past-end, bank start-1,
unaligned, zero/undersized, past-buffer, and wrap cases.

Residual limits, stated plainly:

- Containment is against *declared* banks, not a verified post-S-Boot map.
- An env-supplied `fastboot_addr_r` inside any DRAM bank is accepted (it is
  only ever read, never written, by this path); there is no separate check
  that the address is the LMB Fastboot buffer itself.
- Alignment is 8 bytes — a sanity floor, not a DMA/cache contract.

## Image validation

- **HKUB container** (`hakios.c take_container`, mirrored host-side in
  `m30_board.verify_hkub`): version must be 1, count ≤ 16, header size must
  cover the entry table and fit the container, each entry must fit inside
  the container, and each entry's CRC-32 must match before use. Entry-end
  computation overflow was fixed in audit F8.
- **XNUP payload**: magic required, declared length (`head[1] + 8`) must fit
  the supplied size and the `PAYLOAD_MAX` design limit before copying.
  `pack.py` now rejects a payload file shorter than its declared size.
- **Loader (UEFI app)**: `MZ` magic required; padded to 64 KiB LMB alignment.
- **DTB**: `pack.py` requires FDT magic `0xd00dfeed`; the DTS itself is
  compiled by `dtc` in CI (hard errors fail; warnings tolerated) and parsed
  structurally by `m30_board.py` (root compatibles, GIC/timer/eMMC presence,
  donor-token absence, bank overlap).
- **S-Boot image format**: `m30lte_image_check.c` rejects every format,
  entry address, and secure-boot policy until the manifest promotes
  `SBOOT_IMAGE_FORMAT` / `UBOOT_ENTRY_ADDRESS` / `SECURE_BOOT_POLICY` with
  explicit tokens. Currently all three are UNKNOWN/null, so this is a pure
  fail-closed stub (audit F11).

## Integer-overflow audit summary

Checked and covered by tests where host-compilable: RAM range/bank checks,
pinmux shift computation, HKUB entry end (`offset + size` in 64 bits after
F8), XNUP declared size, `hakios_sum` block-window subtraction
(`count > info.size - first` after the `first > info.size` guard), and
`pack.py` HKUB offsets. `hakios_sum` divides by `info.blksz`; block devices
from U-Boot drivers guarantee non-zero `blksz`, but a hypothetical zero
would fault rather than miscompute — noted, no change (shared driver
contract).

## What remains UNKNOWN (blockers)

`DRAM_POST_SBOOT_MAP`, `PAYLOAD_NON_OVERLAP`, `UBOOT_ENTRY_ADDRESS`,
`ENTRY_EL_CACHE_STATE`, `CNTFRQ_EL0_RUNTIME` — all null in the manifest.
Until direct evidence promotes them, payload placement, entry state, and
timer frequency must not be asserted, and no boot attempt is justified.
