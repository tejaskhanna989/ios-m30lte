# M30 U-Boot Fastboot and Storage Safety

Host/CI-verified configuration audit. No device was involved; "verified"
here means the defconfig, patch, and source were checked by the CI test
suite, not that Fastboot runs on hardware (it cannot: see below).

## Storage-write surface: disabled

The defconfig and patch keep every write path off. CI tests
(`test_m30_memory_safety`, `test_m30_usb_fastboot`, `test_m30_emmc`,
`test_m30_board`, `check-scaffold`) pin the absence of:

- `CONFIG_MMC_WRITE`, `CONFIG_CMD_MMC_SWRITE`, `CONFIG_CMD_MMC_RPMB`
- `CONFIG_FS_FAT_WRITE`
- `CONFIG_FASTBOOT_FLASH`, `CONFIG_FASTBOOT_FLASH_MMC_DEV`,
  `CONFIG_FASTBOOT_FLASH_BLOCK`
- `CONFIG_FASTBOOT_CMD_OEM_FORMAT`, `CONFIG_FASTBOOT_CMD_OEM_PARTCONF`,
  `CONFIG_FASTBOOT_CMD_OEM_BOOTBUS`
- `CONFIG_CMD_BLKMAP`

The generic exynos-mobile Fastboot setup is patched so that, without a flash
backend compiled in, it logs that partition aliases are disabled instead of
requiring an MMC device. `hakios sum` is read-only (`blk_dread` only).
`CONFIG_CMD_MMC=y` and FAT *read* support remain compiled for source-level
bring-up; with `CONFIG_MMC_WRITE` unset there is no `mmc write` path.

## Fastboot command surface

- `boot` is rerouted: `board_late_init()` sets `fastboot_bootcmd` to
  `m30lte_ram_boot` when unset. That command validates address/size against
  `CONFIG_FASTBOOT_BUF_SIZE` and the runtime DRAM banks, accepts only HKUB,
  XNUP, or `MZ` loader magics, and then runs only the RAM paths
  `hakios load fastboot` / `hakios boot`. No flash, erase, partition, reset,
  or legacy-image (`bootm`) call exists in the command (test-enforced by
  source scan after comment/string stripping).
- `reboot-bootloader`, `reboot-fastboot`, and `reboot-recovery` dispatchers
  are NULLed by the board patch because their upstream implementations write
  the BCB in `/misc`. Whether the pinned `fb_command.c` answers a clean
  protocol error for a NULL dispatch (instead of faulting) is **not yet
  verified against the pinned source** (audit F13). Either way they cannot
  write storage; do not rely on a graceful error reply until that check is
  done.
- Plain `reboot` / `continue` Fastboot commands are upstream framework
  behaviour, unchanged by this port; they do not write storage.
- `set_active` remains in the upstream command table. With no flash backend
  compiled in it has no partition device to write to, but this relies on
  upstream `#ifdef` behaviour in the pinned source rather than an M30-side
  guard. Flagged for pinned-source review alongside F13; no change made
  blind.

## Environment override caveat (audit F14)

`fastboot_bootcmd` is only defaulted when unset. An HKUB `env` entry staged
into RAM is imported by `hakios load` and could replace it (or `bootcmd`).
Because no write command is compiled in, the worst case is dispatching a
different RAM-only handler for an image the operator already chose to boot
from RAM. This is a documented HakiOS feature other boards use; it is
recorded here so nobody mistakes `fastboot_bootcmd` for a locked-down
setting.

## USB reality check

Fastboot over USB cannot work on M30 today, for two independent reasons:

1. The DTS USB controller and PHY nodes are `status = "disabled"` (audit
   F10), and there are no clocks/reset/regulator bindings (`VENDOR_USB_RESETS`
   and friends are UNKNOWN/null).
2. `m30lte_usb_phy.c` returns `-EOPNOTSUPP` for every PHY operation; no
   Exynos7904 PHY variant is selected (no donor Exynos7870/850 tables).

The generic DWC3 gadget stack and `CONFIG_USB_FUNCTION_FASTBOOT=y` *compile*
into the image, which is exactly why the configuration tests matter: the
safety property enforced today is "if this code ever runs, it cannot write
storage", not "Fastboot works".

## Malformed-input behaviour

Filesize/address come from the Fastboot staging env; both are range-checked
before any dereference (see `M30_UBOOT_MEMORY_SAFETY.md`). Truncated HKUB /
XNUP contents fail CRC/length checks in the shared loader before execution.
Every rejection path in `m30lte_ram_boot` returns failure to the Fastboot
protocol; no partial dispatch occurs (the `hakios load` step runs only after
all checks pass).

## Explicitly not added

No `flash`, `erase`, `oem format`, partition, PIT, or download-mode command
was added or enabled by this audit. Enabling any of them requires new
evidence and a separate, reviewed change — not a config flip.
