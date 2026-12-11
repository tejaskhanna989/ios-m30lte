// SPDX-License-Identifier: GPL-2.0
/*
 * M30 Exynos USB PHY component boundary.
 *
 * Registers M30's verified `samsung,exynos-usbdrd-phy` node. Pinned U-Boot
 * has Exynos7870 and Exynos850 register programs, not a verified M30 /
 * Exynos7904 PHY variant. No donor PHY register table is selected. No clocks,
 * reset, PMU offsets in DTS, pinctrl, regulator or PHY value is fabricated.
 *
 * Every operation fails closed with -EOPNOTSUPP. Controller integration can
 * bind to this provider, but USB device mode cannot start without a verified
 * M30 PHY implementation. Source-level registration is not hardware proof.
 */
#include <dm.h>
#include <errno.h>
#include <generic-phy.h>

static int m30lte_usbdrd_phy_unsupported(struct phy *phy)
{
	(void)phy;
	return -EOPNOTSUPP;
}

static const struct phy_ops m30lte_usbdrd_phy_ops = {
	.init		= m30lte_usbdrd_phy_unsupported,
	.exit		= m30lte_usbdrd_phy_unsupported,
	.reset		= m30lte_usbdrd_phy_unsupported,
	.power_on	= m30lte_usbdrd_phy_unsupported,
	.power_off	= m30lte_usbdrd_phy_unsupported,
};

static const struct udevice_id m30lte_usbdrd_phy_ids[] = {
	{ .compatible = "samsung,exynos-usbdrd-phy" },
	{ /* sentinel */ }
};

U_BOOT_DRIVER(m30lte_usbdrd_phy) = {
	.name		= "m30lte_usbdrd_phy",
	.id		= UCLASS_PHY,
	.of_match	= m30lte_usbdrd_phy_ids,
	.ops		= &m30lte_usbdrd_phy_ops,
};
