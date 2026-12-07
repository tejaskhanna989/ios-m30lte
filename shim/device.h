/*
 * Device abstraction for the boot shim.
 *
 * Targets the Galaxy M30 SM-M305F (m30lte, Samsung Exynos 7904 / S5E7904).
 * This header adds a struct device_config so the same shim source can be
 * built for other devices (starting with the Galaxy M30 / m30lte).
 *
 * Each device provides a const struct device_config instance in
 * shim/devices/<name>.c. shim_main() selects one at runtime (later: from
 * the DTB or a build-time option).
 */
#pragma once
#include <stdint.h>

/* String fields are inline arrays, never pointers: the shim is linked at 0 and
 * loaded at a nonzero physical address, so only PC-relative code is valid. An
 * absolute pointer initializer would point at link-time offset 0 and be wrong
 * on device. */
#define DEV_NAME_LEN		16
#define DEV_EVIDENCE_LEN	160
#define DEV_UNRESOLVED_LEN	320

struct device_config {
	char name[DEV_NAME_LEN];

	/* Boot image format */
	int samsung_boot;	/* 1: Samsung Odin/Heimdall package, 0: Android boot.img v2 */

	/* Memory */
	uint64_t phys_base;
	uint64_t mem_size;

	/* Framebuffer (ABL / bootloader splash) */
	uint64_t fb_phys;
	uint64_t fb_size;
	int fb_w, fb_h, fb_stride;

	/* GICv2 (arm,cortex-a15-gic; HAS_GIC_V2=1) */
	int has_gic_v3;		/* 0: GICv2 MMIO only; skip GICv3 sysreg diagnostics */
	uint64_t gicd_base, gicd_size;
	uint64_t gicr_base, gicr_size;
	int vtimer_intid, ptimer_intid, sgi_intid;
	unsigned timebase;

	/* PSCI / SMC */
	uint64_t psci_version;
	uint64_t psci_cpu_on, psci_cpu_off, psci_cpu_suspend;
	uint64_t psci_system_reset, psci_features;

	/* Storage */
	int has_ufs;		/* 1: UFS host (m30), 0: eMMC (m30lte) */
	uint64_t ufs_base, ufs_size;	/* used when has_ufs */
	uint64_t emmc_base, emmc_size;	/* used when !has_ufs */

	/* Restart / power-off */
	uint64_t restart_reason;
	uint32_t restart_magic;
	uint64_t pshold;

	/* Evidence tracking */
	char evidence_source[DEV_EVIDENCE_LEN];	/* where values came from; NOT hardware-verified unless hardware_verified */
	int hardware_verified;		/* 0 until proven on real SM-M305F; loader rejects unresolved-for-boot */
	char unresolved[DEV_UNRESOLVED_LEN];	/* comma-list of unresolved hardware facts */

/* CPU topology */
	int nr_cpus;
	int nr_clusters;
	int cluster0_cpus, cluster1_cpus;
};

/*
 * Resolve the active device config through a function so the address is
 * computed PC-relatively at runtime. `dev` is kept as a convenience macro for
 * the existing shim code.
 */
const struct device_config *m30_device(void);
#define dev (m30_device())

/* M30 hardware-readiness gate; rejects unresolved facts. */
int m30lte_hardware_ready(const struct device_config *d, const char **why);
