// SPDX-License-Identifier: GPL-2.0
/* Pure RAM-only image range and format checks. */
#include <limits.h>

#include "m30lte_ram_boot.h"

int m30lte_ram_range_check(uint64_t address, uint64_t size,
			   uint64_t buffer_size)
{
	if (!address)
		return -1;
	/* Images are only ever staged at LMB/fastboot-buffer alignment.
	 * An unaligned address means the env value was not produced by the
	 * staging path, so reject it instead of guessing a safe interpretation. */
	if (address & 7ULL)
		return -1;
	if (size < 4)
		return -1;
	if (size > buffer_size)
		return -1;
	if (address > UINT64_MAX - size)
		return -1;
	return 0;
}

int m30lte_ram_banks_check(uint64_t address, uint64_t size,
			   const uint64_t banks[][2], unsigned int count)
{
	unsigned int index;

	if (m30lte_ram_range_check(address, size, UINT64_MAX))
		return -1;
	if (!banks)
		return -1;

	for (index = 0; index < count; index++) {
		uint64_t base = banks[index][0];
		uint64_t bank_size = banks[index][1];

		if (!bank_size || address < base)
			continue;
		if (address - base >= bank_size)
			continue;
		if (size <= bank_size - (address - base))
			return 0;
	}
	return -1;
}

enum m30lte_image_format m30lte_image_format(const uint8_t magic[4])
{
	if (!magic)
		return M30LTE_IMAGE_UNKNOWN;
	if (magic[0] == 'H' && magic[1] == 'K' && magic[2] == 'U' &&
	    magic[3] == 'B')
		return M30LTE_IMAGE_HKUB;
	if (magic[0] == 'X' && magic[1] == 'N' && magic[2] == 'U' &&
	    magic[3] == 'P')
		return M30LTE_IMAGE_XNUP;
	if (magic[0] == 'M' && magic[1] == 'Z')
		return M30LTE_IMAGE_LOADER;
	return M30LTE_IMAGE_UNKNOWN;
}
