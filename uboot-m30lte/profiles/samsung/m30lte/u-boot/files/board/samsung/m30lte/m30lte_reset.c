// SPDX-License-Identifier: GPL-2.0
/*
 * M30 reset component boundary.
 *
 * This registers a UCLASS_RESET provider shape without pretending that any
 * Exynos7904 reset register/bit or peripheral reset ID has been verified.
 * Every request is rejected. No register is read or written. If no M30 reset
 * binding is added, this driver remains uninstantiated.
 */
#include <dm.h>
#include <errno.h>
#include <reset-uclass.h>

#if CONFIG_IS_ENABLED(DM_RESET)

static int m30lte_reset_request(struct reset_ctl *reset_ctl)
{
	(void)reset_ctl;
	return -EOPNOTSUPP;
}

static int m30lte_reset_assert(struct reset_ctl *reset_ctl)
{
	(void)reset_ctl;
	return -EOPNOTSUPP;
}

static int m30lte_reset_deassert(struct reset_ctl *reset_ctl)
{
	(void)reset_ctl;
	return -EOPNOTSUPP;
}

static int m30lte_reset_status(struct reset_ctl *reset_ctl)
{
	(void)reset_ctl;
	return -EOPNOTSUPP;
}

static const struct reset_ops m30lte_reset_ops = {
	.request	= m30lte_reset_request,
	.rst_assert	= m30lte_reset_assert,
	.rst_deassert	= m30lte_reset_deassert,
	.rst_status	= m30lte_reset_status,
};

U_BOOT_DRIVER(m30lte_reset) = {
	.name	= "m30lte_reset",
	.id	= UCLASS_RESET,
	.ops	= &m30lte_reset_ops,
	/* No DTS match is exposed until verified reset registers and IDs exist. */
};

#endif /* CONFIG_IS_ENABLED(DM_RESET) */
