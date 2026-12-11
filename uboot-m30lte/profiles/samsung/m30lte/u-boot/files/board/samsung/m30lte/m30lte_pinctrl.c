// SPDX-License-Identifier: GPL-2.0
/*
 * Copyright (c) 2013 Samsung Electronics Co., Ltd.
 * Register-layout evidence from pinned vendor pinctrl-exynos.c (GPL-2.0).
 *
 * M30 source-level pinctrl support. Only evidence-backed states are accepted:
 *   - UART controller 0: uart2-bus
 *   - eMMC controller 2: sd0-clk/sd0-cmd/sd0-rdqs/sd0-bus-width1/4/8
 * All other states return -EOPNOTSUPP. No unlisted pin, function, pull,
 * drive-strength, timing or board pin value is guessed.
 */
#include <dm.h>
#include <dm/pinctrl.h>
#include <errno.h>
#include <string.h>
#include <asm/io.h>

#include "m30lte_pinmux_bitfields.h"

/* Verified controller bases and register layout (vendor pinctrl-exynos.c). */
#define M30LTE_PINCTRL0_BASE	0x11CB0000UL
#define M30LTE_PINCTRL2_BASE	0x13430000UL
#define M30LTE_CON_OFFSET	0x00
#define M30LTE_DAT_OFFSET	0x04	/* retained layout reference; not programmed */
#define M30LTE_PUD_OFFSET	0x08
#define M30LTE_DRV_OFFSET	0x0c
#define M30LTE_PIN_FIELD_WIDTH	4

/* Verified UART2 `uart2-bus`, controller 0. */
#define M30LTE_GPQ0_OFFSET	0x0a0
#define M30LTE_UART2_FUNC	2
#define M30LTE_UART2_PUD	0
#define M30LTE_UART2_PIN_RX	3
#define M30LTE_UART2_PIN_TX	4

/* Verified eMMC `sd0_*`, controller 2. */
#define M30LTE_GPF0_OFFSET	0x000
#define M30LTE_GPF2_OFFSET	0x020
#define M30LTE_SD0_FUNC		2
#define M30LTE_SD0_DRV		3

struct m30lte_pinctrl_priv {
	ulong base;
};

static bool m30lte_name_is(struct udevice *dev, const char *name)
{
	const char *node_name = dev_read_name(dev);

	return node_name && !strcmp(node_name, name);
}

static bool m30lte_pins_match(struct udevice *config, const char *const *expected,
			      unsigned int count)
{
	int actual = dev_read_string_count(config, "samsung,pins");
	unsigned int index;

	if (actual < 0 || (unsigned int)actual != count || count > 16)
		return false;

	for (index = 0; index < count; index++) {
		const char *name = NULL;
		unsigned int other;
		unsigned int seen = 0;

		if (dev_read_string_index(config, "samsung,pins", index, &name))
			return false;
		if (!name)
			return false;
		/*
		 * Require a bijection: every expected pin exactly once. A
		 * duplicated actual pin must not be able to hide a missing
		 * expected pin that happens to share the same count.
		 */
		for (other = 0; other < count; other++) {
			if (!strcmp(name, expected[other]))
				seen++;
		}
		if (seen != 1)
			return false;
		for (other = 0; other < index; other++) {
			const char *previous = NULL;

			if (dev_read_string_index(config, "samsung,pins", other,
						  &previous) || !previous)
				return false;
			if (!strcmp(name, previous))
				return false;
		}
	}
	return true;
}

static bool m30lte_pins_are_uart2(struct udevice *config)
{
	static const char *const pins[] = { "gpq0-3", "gpq0-4" };

	return m30lte_pins_match(config, pins, 2);
}

static bool m30lte_read_u32(struct udevice *config, const char *property,
			    u32 expected)
{
	u32 value;

	return !dev_read_u32(config, property, &value) && value == expected;
}

static int m30lte_set_uart2_bus(struct udevice *dev, struct udevice *config)
{
	struct m30lte_pinctrl_priv *priv = dev_get_priv(dev);
	u32 func, pud, tmp;
	u32 con, con_updated;
	u32 pud_val, pud_updated;
	ulong bank;

	if (!m30lte_pins_are_uart2(config))
		return -EINVAL;
	if (dev_read_u32(config, "samsung,pin-function", &func) ||
	    func != M30LTE_UART2_FUNC)
		return -EINVAL;
	if (dev_read_u32(config, "samsung,pin-pud", &pud) ||
	    pud != M30LTE_UART2_PUD)
		return -EINVAL;
	if (dev_read_u32(config, "samsung,pin-drv", &tmp) == 0)
		return -EOPNOTSUPP;
	if (dev_read_u32(config, "samsung,pin-val", &tmp) == 0)
		return -EOPNOTSUPP;
	if (dev_read_u32(config, "samsung,pin-con-pdn", &tmp) == 0)
		return -EOPNOTSUPP;
	if (dev_read_u32(config, "samsung,pin-pud-pdn", &tmp) == 0)
		return -EOPNOTSUPP;

	if (priv->base != M30LTE_PINCTRL0_BASE)
		return -EOPNOTSUPP;

	bank = priv->base + M30LTE_GPQ0_OFFSET;
	con = readl((void *)(bank + M30LTE_CON_OFFSET));
	pud_val = readl((void *)(bank + M30LTE_PUD_OFFSET));
	con_updated = m30lte_pinmux_set_field(con, M30LTE_UART2_PIN_RX,
					      M30LTE_PIN_FIELD_WIDTH,
					      M30LTE_UART2_FUNC);
	con_updated = m30lte_pinmux_set_field(con_updated, M30LTE_UART2_PIN_TX,
					      M30LTE_PIN_FIELD_WIDTH,
					      M30LTE_UART2_FUNC);
	pud_updated = m30lte_pinmux_set_field(pud_val, M30LTE_UART2_PIN_RX,
					      M30LTE_PIN_FIELD_WIDTH,
					      M30LTE_UART2_PUD);
	pud_updated = m30lte_pinmux_set_field(pud_updated, M30LTE_UART2_PIN_TX,
					      M30LTE_PIN_FIELD_WIDTH,
					      M30LTE_UART2_PUD);

	writel(con_updated, (void *)(bank + M30LTE_CON_OFFSET));
	writel(pud_updated, (void *)(bank + M30LTE_PUD_OFFSET));
	return 0;
}

struct m30lte_pin_spec {
	const char *name;
	const char *const *pins;
	unsigned int nr_pins;
	u32 controller_base;
	u32 bank_offset;
	u32 pud;
	const u8 *pin_numbers;	/* optional; defaults to 0..nr_pins-1 */
};

static int m30lte_set_emmc_group(struct udevice *dev, struct udevice *config,
				 const struct m30lte_pin_spec *spec)
{
	struct m30lte_pinctrl_priv *priv = dev_get_priv(dev);
	ulong bank;
	unsigned int index;

	if (!m30lte_pins_match(config, spec->pins, spec->nr_pins))
		return -EINVAL;
	if (!m30lte_read_u32(config, "samsung,pin-function", M30LTE_SD0_FUNC))
		return -EINVAL;
	if (!m30lte_read_u32(config, "samsung,pin-pud", spec->pud))
		return -EINVAL;
	if (!m30lte_read_u32(config, "samsung,pin-drv", M30LTE_SD0_DRV))
		return -EINVAL;
	{
		u32 tmp;
		if (dev_read_u32(config, "samsung,pin-val", &tmp) == 0)
			return -EOPNOTSUPP;
		if (dev_read_u32(config, "samsung,pin-con-pdn", &tmp) == 0)
			return -EOPNOTSUPP;
		if (dev_read_u32(config, "samsung,pin-pud-pdn", &tmp) == 0)
			return -EOPNOTSUPP;
	}

	if (priv->base != spec->controller_base)
		return -EOPNOTSUPP;

	bank = priv->base + spec->bank_offset;
	/* Read-modify-write preserves other pins; properties validated above. */
	for (index = 0; index < spec->nr_pins; index++) {
		unsigned int pin = spec->pin_numbers ? spec->pin_numbers[index] : index;
		u32 con = readl((void *)(bank + M30LTE_CON_OFFSET));
		u32 pud_val = readl((void *)(bank + M30LTE_PUD_OFFSET));
		u32 drv = readl((void *)(bank + M30LTE_DRV_OFFSET));
		u32 con_updated = m30lte_pinmux_set_field(con, pin, M30LTE_PIN_FIELD_WIDTH,
							  M30LTE_SD0_FUNC);
		u32 pud_updated = m30lte_pinmux_set_field(pud_val, pin, M30LTE_PIN_FIELD_WIDTH,
							  spec->pud);
		u32 drv_updated = m30lte_pinmux_set_field(drv, pin, M30LTE_PIN_FIELD_WIDTH,
							  M30LTE_SD0_DRV);

		writel(con_updated, (void *)(bank + M30LTE_CON_OFFSET));
		writel(pud_updated, (void *)(bank + M30LTE_PUD_OFFSET));
		writel(drv_updated, (void *)(bank + M30LTE_DRV_OFFSET));
	}

	return 0;
}

static int m30lte_pinctrl_set_state(struct udevice *dev,
				    struct udevice *config)
{
	static const char *const sd0_clk[] = { "gpf0-0" };
	static const char *const sd0_cmd[] = { "gpf0-1" };
	static const char *const sd0_rdqs[] = { "gpf0-2" };
	static const char *const sd0_bus1[] = { "gpf2-0" };
	static const char *const sd0_bus4[] = { "gpf2-1", "gpf2-2", "gpf2-3" };
	static const char *const sd0_bus8[] = { "gpf2-4", "gpf2-5", "gpf2-6", "gpf2-7" };
	static const u8 sd0_cmd_pin_number[] = { 1 };
	static const u8 sd0_rdqs_pin_number[] = { 2 };
	static const u8 bus4_pin_numbers[] = { 1, 2, 3 };
	static const u8 bus8_pin_numbers[] = { 4, 5, 6, 7 };
	const struct m30lte_pin_spec sd0_specs[] = {
		{ "sd0-clk", sd0_clk, 1, M30LTE_PINCTRL2_BASE, M30LTE_GPF0_OFFSET, 0, NULL },
		{ "sd0-cmd", sd0_cmd, 1, M30LTE_PINCTRL2_BASE, M30LTE_GPF0_OFFSET, 3, sd0_cmd_pin_number },
		{ "sd0-rdqs", sd0_rdqs, 1, M30LTE_PINCTRL2_BASE, M30LTE_GPF0_OFFSET, 1, sd0_rdqs_pin_number },
		{ "sd0-bus-width1", sd0_bus1, 1, M30LTE_PINCTRL2_BASE, M30LTE_GPF2_OFFSET, 3, NULL },
		{ "sd0-bus-width4", sd0_bus4, 3, M30LTE_PINCTRL2_BASE, M30LTE_GPF2_OFFSET, 3, bus4_pin_numbers },
		{ "sd0-bus-width8", sd0_bus8, 4, M30LTE_PINCTRL2_BASE, M30LTE_GPF2_OFFSET, 3, bus8_pin_numbers },
	};
	unsigned int index;

	if (m30lte_name_is(config, "uart2-bus"))
		return m30lte_set_uart2_bus(dev, config);

	for (index = 0; index < ARRAY_SIZE(sd0_specs); index++) {
		if (m30lte_name_is(config, sd0_specs[index].name))
			return m30lte_set_emmc_group(dev, config, &sd0_specs[index]);
	}

	return -EOPNOTSUPP;
}

static const struct pinctrl_ops m30lte_pinctrl_ops = {
	.set_state = m30lte_pinctrl_set_state,
};

static int m30lte_pinctrl_probe(struct udevice *dev)
{
	struct m30lte_pinctrl_priv *priv = dev_get_priv(dev);
	fdt_addr_t base = dev_read_addr(dev);

	if (base == FDT_ADDR_T_NONE)
		return -EINVAL;
	priv->base = base;
	return 0;
}

static const struct udevice_id m30lte_pinctrl_ids[] = {
	{ .compatible = "samsung,exynos7885-pinctrl" },
	{ /* sentinel */ }
};

U_BOOT_DRIVER(m30lte_pinctrl) = {
	.name		= "m30lte_pinctrl",
	.id		= UCLASS_PINCTRL,
	.of_match	= m30lte_pinctrl_ids,
	.priv_auto	= sizeof(struct m30lte_pinctrl_priv),
	.ops		= &m30lte_pinctrl_ops,
	.probe		= m30lte_pinctrl_probe,
};
