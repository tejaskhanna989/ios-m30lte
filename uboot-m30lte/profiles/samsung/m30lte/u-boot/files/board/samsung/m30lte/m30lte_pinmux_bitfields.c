/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Pure bitfield helper shared by the M30 pinmux path and host tests.
 * It changes only the selected per-pin field, matching Samsung pinctrl layout.
 */
#include "m30lte_pinmux_bitfields.h"

uint32_t m30lte_pinmux_set_field(uint32_t reg, unsigned int pin,
				 unsigned int width, uint32_t value)
{
	uint32_t mask;
	unsigned int shift;

	if (!width || width > 31)
		return reg;
	/* pin * width must not wrap before the range check below. */
	if (pin > 0xffffffffU / width)
		return reg;
	shift = pin * width;
	if (shift > 32 || shift + width > 32)
		return reg;

	mask = (1U << width) - 1U;

	return (reg & ~(mask << shift)) | ((value & mask) << shift);
}
