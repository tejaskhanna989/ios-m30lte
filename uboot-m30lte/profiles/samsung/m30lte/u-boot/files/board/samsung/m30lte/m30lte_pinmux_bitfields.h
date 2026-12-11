/* SPDX-License-Identifier: GPL-2.0 */
#ifndef M30LTE_PINMUX_BITFIELDS_H
#define M30LTE_PINMUX_BITFIELDS_H

#ifdef __UBOOT__
#include <linux/types.h>	/* U-Boot provides a dummy <stdint.h>. */
#else
#include <stdint.h>
#endif

uint32_t m30lte_pinmux_set_field(uint32_t reg, unsigned int pin,
				 unsigned int width, uint32_t value);

#endif
