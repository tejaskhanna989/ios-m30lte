// SPDX-License-Identifier: GPL-2.0
/*
 * M30 S-Boot image format validation header.
 *
 * Fail-closed validation until S-Boot behavior is verified with explicit evidence.
 * Do not use this to claim hardware compatibility.
 */

#ifndef M30LTE_SBOOT_IMAGE_CHECK_H
#define M30LTE_SBOOT_IMAGE_CHECK_H

#ifdef __UBOOT__
#include <linux/types.h>	/* U-Boot provides a dummy <stdint.h>. */
#else
#include <stdint.h>
#endif
#include <errno.h>

/* Verified S-Boot image format classification (UNKNOWN until VERIFIED with tokens) */
enum m30lte_sboot_format {
    M30LTE_SBOOT_UNKNOWN = 0,
    /* M30LTE_SBOOT_HKUB, M30LTE_SBOOT_XNUP, M30LTE_SBOOT_LOADER added when format VERIFIED */
};

/* Format validation: returns UNKNOWN until format is VERIFIED with explicit tokens */
enum m30lte_sboot_format m30lte_sboot_check_format(const uint8_t magic[4]);

/* Entry address validation: returns -EINVAL until entry address VERIFIED */
int m30lte_sboot_check_entry_address(uint64_t address);

/* Secure boot policy validation: returns -EINVAL until policy VERIFIED */
int m30lte_sboot_check_secure_policy(uint32_t policy);

#endif /* M30LTE_SBOOT_IMAGE_CHECK_H */
