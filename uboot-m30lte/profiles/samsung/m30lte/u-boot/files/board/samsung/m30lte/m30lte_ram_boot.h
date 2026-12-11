/* SPDX-License-Identifier: GPL-2.0 */
#ifndef M30LTE_RAM_BOOT_H
#define M30LTE_RAM_BOOT_H

#ifdef __UBOOT__
#include <linux/types.h>
#else
#include <stdint.h>
#endif

enum m30lte_image_format {
	M30LTE_IMAGE_UNKNOWN = 0,
	M30LTE_IMAGE_HKUB,
	M30LTE_IMAGE_XNUP,
	M30LTE_IMAGE_LOADER,
};

int m30lte_ram_range_check(uint64_t address, uint64_t size,
			   uint64_t buffer_size);
int m30lte_ram_banks_check(uint64_t address, uint64_t size,
			   const uint64_t banks[][2], unsigned int count);
enum m30lte_image_format m30lte_image_format(const uint8_t magic[4]);

#endif
