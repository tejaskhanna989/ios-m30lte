// SPDX-License-Identifier: GPL-2.0
/*
 * Safe Fastboot `boot` dispatch for M30.
 *
 * Reached only because board_late_init() sets `fastboot_bootcmd` when no
 * caller has chosen another explicitly authorized handler. It reads only RAM
 * and rejects every other image form. No flash, erase, partition, reset,
 * storage or legacy-image path is called.
 */
#include <command.h>
#include <env.h>
#include <errno.h>
#include <mapmem.h>
#include <string.h>

#include <asm/global_data.h>
#include <linux/errno.h>
#include <linux/sizes.h>

#include "m30lte_ram_boot.h"

DECLARE_GLOBAL_DATA_PTR;

static int m30lte_ram_boot(struct cmd_tbl *cmdtp, int flag, int argc,
			   char *const argv[])
{
	uint64_t address, size;
	uint64_t banks[CONFIG_NR_DRAM_BANKS][2] = {{0}};
	uint8_t magic[4];
	enum m30lte_image_format format;
	unsigned int bank_count = 0;
	unsigned int index;

	(void)cmdtp; (void)flag; (void)argc; (void)argv;

	address = env_get_hex("fastboot_addr_r", 0);
	size = env_get_hex("filesize", 0);

	if (m30lte_ram_range_check(address, size, CONFIG_FASTBOOT_BUF_SIZE)) {
		printf("m30lte-ram-boot: rejected address/size (addr=%llx size=%llx buf=%x)\n",
		       (unsigned long long)address, (unsigned long long)size,
		       CONFIG_FASTBOOT_BUF_SIZE);
		return CMD_RET_FAILURE;
	}

	if (gd && gd->bd) {
		for (index = 0; index < CONFIG_NR_DRAM_BANKS; index++) {
			if (!gd->bd->bi_dram[index].size)
				continue;
			banks[bank_count][0] = gd->bd->bi_dram[index].start;
			banks[bank_count][1] = gd->bd->bi_dram[index].size;
			bank_count++;
		}
	}

	if (m30lte_ram_banks_check(address, size, banks, bank_count)) {
		printf("m30lte-ram-boot: image is not contained in a known DRAM bank\n");
		return CMD_RET_FAILURE;
	}

	memcpy(magic, map_sysmem((phys_addr_t)address, sizeof(magic)),
	       sizeof(magic));
	format = m30lte_image_format(magic);
	if (format == M30LTE_IMAGE_UNKNOWN) {
		printf("m30lte-ram-boot: unknown image; only HKUB, XNUP or loader.efi accepted\n");
		return CMD_RET_FAILURE;
	}

	printf("m30lte-ram-boot: RAM-only %s at %llx, %llu bytes\n",
	       format == M30LTE_IMAGE_HKUB ? "HKUB" :
	       format == M30LTE_IMAGE_XNUP ? "XNUP" : "loader",
	       (unsigned long long)address, (unsigned long long)size);

#if CONFIG_IS_ENABLED(CMD_HAKIOS)
	if (run_command("hakios load fastboot", 0))
		return CMD_RET_FAILURE;
	if (run_command("hakios boot", 0))
		return CMD_RET_FAILURE;
	return CMD_RET_SUCCESS;
#else
	printf("m30lte-ram-boot: shared HakiOS command not enabled\n");
	return CMD_RET_FAILURE;
#endif
}

U_BOOT_CMD(
	m30lte-ram-boot, 1, 0, m30lte_ram_boot,
	"safe M30 RAM-only Fastboot boot dispatch",
	"Fastboot boot uses this command. No flash, erase, partition or legacy-image path."
);
