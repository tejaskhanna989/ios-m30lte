// SPDX-License-Identifier: GPL-2.0
/*
 * Samsung Galaxy M30 SM-M305F (m30lte) source-level board glue.
 *
 * This file adds only M30-specific logic that is independent of unverified
 * hardware values. It reuses the generic Exynos mobile handoff in
 * board/samsung/exynos-mobile/exynos-mobile.c (previous-stage FDT parsing,
 * DRAM bank discovery, timer setup, fastboot buffer allocation). It does not
 * initialize clocks, pinctrl, PMU, DDR, USB PHY, display or regulators: no
 * Exynos7904 U-Boot register table or verified binding exists for those.
 *
 * SOURCE-LEVEL ONLY. Nothing here proves S-Boot acceptance, U-Boot execution,
 * Fastboot operation, payload validity or iOS boot on physical hardware.
 */
#include <dm/device.h>
#include <env.h>
#include <init.h>
#include <lmb.h>
#include <linux/sizes.h>

DECLARE_GLOBAL_DATA_PTR;

/*
 * serial_s5p.c calls get_uart_clk() on ARM64 when CONFIG_CLK_EXYNOS is absent.
 * The only defensible value available is the oscillator/timer frequency
 * declared in the exact-model vendor DTS. It is NOT a measured UART source
 * clock: the M30 clock controller binding is MISSING upstream and must be
 * verified before the console can be trusted at a non-debug baud rate.
 */
unsigned long get_uart_clk(int dev_index)
{
	if (dev_index != 2)
		return 0;

	return CONFIG_DEBUG_UART_CLOCK;
}

int checkboard(void)
{
	printf("Board: Samsung Galaxy M30 SM-M305F (m30lte) [source-level]\n");
	/* Board identification: match against the exact-model DTS compatibles.
	 * A match proves only which DTB was supplied, not hardware identity. */
	if (gd->fdt_blob) {
		bool soc = of_machine_is_compatible("samsung,exynos7904");
		bool board = of_machine_is_compatible("samsung,m30lte");
		printf("DT match: exynos7904=%s m30lte=%s\n",
		       soc ? "yes" : "no", board ? "yes" : "no");
	}
	return 0;
}

/*
 * Reserve a staging buffer from the LMB instead of hard-coding an address.
 * This keeps the payload range out of U-Boot's own relocation and malloc
 * areas. The HakiOS 64 MiB design limit is a software limit; its non-overlap
 * with S-Boot firmware, DTB, framebuffer and CP/reserved regions is UNKNOWN
 * until an authorized read-only memory-map capture is available.
 */
int board_late_init(void)
{
	phys_addr_t payload_addr;

	if (!lmb_alloc_mem(LMB_MEM_ALLOC_ANY, SZ_2M, &payload_addr, SZ_64M,
			   LMB_NONE)) {
		env_set_hex("m30lte_payload_addr_r", payload_addr);
		env_set_hex("m30lte_payload_size_r", SZ_64M);
	} else {
		printf("m30lte: no LMB range for the HakiOS staging buffer\n");
	}

	if (!env_get("fastboot_bootcmd"))
		env_set("fastboot_bootcmd", "m30lte_ram_boot");

	env_set("m30lte_board", "source-level");
	return 0;
}
