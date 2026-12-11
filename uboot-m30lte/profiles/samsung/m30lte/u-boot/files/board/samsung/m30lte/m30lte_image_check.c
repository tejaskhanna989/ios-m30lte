// SPDX-License-Identifier: GPL-2.0
/*
 * M30 S-Boot image format validation.
 *
 * Validates that images presented for S-Boot handoff meet source-level
 * evidence requirements. All checks fail-closed: unknown formats and
 * unverified values result in rejection.
 *
 * DO NOT use this to claim hardware compatibility. Passing does not
 * prove S-Boot acceptance, U-Boot execution, or iOS boot on physical
 * hardware. Only VERIFIED with explicit tokens may set
 * safe_for_implementation=true.
 */

#include <errno.h>
#include <stdint.h>

#include "m30lte_image_check.h"

/* Verified S-Boot image format tokens (from M30_EVIDENCE_MANIFEST.md):
 * - SBOOT_IMAGE_FORMAT: UNKNOWN; kernel starts at 0x80080000 per preserved log
 * - No verified image format, signature policy, or handoff parameters
 * - Every operation fails closed with -EOPNOTSUPP when format is not VERIFIED
 *
 * The classification enum is defined once, in m30lte_image_check.h. Do not
 * redefine it here: a second local definition would silently diverge from
 * the header as soon as a VERIFIED format is added.
 */

/*
 * m30lte_sboot_check_format - Validate image format against evidence.
 * @magic: 4-byte image magic bytes
 * @return: classification enum; always UNKNOWN until format is VERIFIED
 * with explicit tokens from evidence manifest.
 */
enum m30lte_sboot_format m30lte_sboot_check_format(const uint8_t magic[4])
{
    /* Until SBOOT_IMAGE_FORMAT is VERIFIED with explicit tokens,
     * every format is rejected */
    (void)magic;

    /* TODO: When SBOOT_IMAGE_FORMAT is verified with explicit tokens,
     * add format checks here. Do not add until then. */

    return M30LTE_SBOOT_UNKNOWN;
}

/*
 * m30lte_sboot_check_entry_address - Validate entry address.
 * @address: proposed entry address
 * @return: 0 if address matches verified evidence, -EINVAL otherwise.
 *
 * Until S-Boot entry address is VERIFIED, all addresses are rejected.
 * The preserved log mentions 0x80080000 but this does not authorize
 * any implementation: UNKNOWN means null, not a permitted value.
 */
int m30lte_sboot_check_entry_address(uint64_t address)
{
    /* Until S-Boot entry address is VERIFIED with explicit tokens,
     * all entry addresses are rejected */
    (void)address;

    /* TODO: When entry address is VERIFIED with explicit tokens,
     * add address check here. Do not add until then. */

    return -EINVAL;
}

/*
 * m30lte_sboot_check_secure_policy - Validate secure boot policy.
 * @policy: proposed policy identifier
 * @return: 0 if policy matches verified evidence, -EINVAL otherwise.
 *
 * Until SECURE_BOOT_POLICY is VERIFIED, all policies are rejected.
 * No verified signature or integrity policy exists for U-Boot images
 * on SM-M305F.
 */
int m30lte_sboot_check_secure_policy(uint32_t policy)
{
    (void)policy;

    /* Until SECURE_BOOT_POLICY is VERIFIED with explicit tokens,
     * all policies are rejected */

    return -EINVAL;
}
