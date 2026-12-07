/*
 * Galaxy M30 SM-M305F (m30lte, Samsung Exynos 7904 / S5E7904) device config.
 *
 * CORRECTED from recovered template which said Samsung Exynos 7885; M30 SM-M305F is Exynos 7904.
 * M30 SM-M305F is Exynos 7904. ONLY device targeted. Shim + XNU M30LTE +
 * mkadt use this layout.
 *
 * Value provenance: recovered source + project M30 evidence
 * (tools/mkadt.py actual-M30 notes, saved M30 ADT m30lte_gicv2_20261117.adt /
 * m30_adt_expected in osfmk/arm64/sweet_early_adt_readback.h, patches
 * 0004/0402/9998b/9998e, NOTES.md, prior pstore captures). 
 *
 * NOT physical re-verification on this run. hardware_verified=0.
 * Values NOT proven on hardware are marked UNRESOLVED (0 / comment); the
 * loader REJECTS configs requiring unresolved facts for physical boot.
 * NO speculative hardware. NO invented addresses. NOT claiming ready.
 */
#include "../device.h"

/* UNRESOLVED marker values (must not be used for physical boot). */
#define UNRESOLVED_U64 0xffffffffffffffffULL

const struct device_config m30lte_config = {
	.name = "m30lte",

	/* Samsung M30 SM-M305F, Exynos 7904. saved ADT compatible:
	   samsung,m30lte + samsung,exynos7904 + AppleARM (+D22AP+iPhone10,3 in saved M30_ADT) */
	.evidence_source = "mkadt.py+saved m30_adt_expected+patches+NOTES+recovered shim; NOT hardware-verified this run",
	.hardware_verified = 0,
	.unresolved = "restart_reason,restart_magic,pshold,machineType,timebase_CNTFRQ_EL0,"
	              "psci_version_on_M30,samsung_DTB_address,actual_incoming_x0-x3,"
	              "incoming_EL_MMU_cache_state,memory_reservations,"
	              "m30_adt_KVA_delta_on_hardware,m30_adt_restore_on_hardware,"
	              "hardware_verification",

	.samsung_boot = 1,	/* Samsung Odin/Heimdall + recovered mkbootimg bootimg v2 */

	/* Memory: mkadt authoritative ADT + saved ADT. PHYS_BASE=RAM base, NOT DTB.
	   /chosen says dram-base=0x80000000, dram-size=0x3D900000 (window end
	   0xbd900000, matching M30_ADT_PHYS_LIMIT). The live DT first bank is
	   0x3DA00000 bytes total; the last 1 MiB is outside the managed window. */
	.phys_base = 0x80000000UL,	/* dram-base; PHYS_BASE!=DTB; NOT verified hw this run */
	.mem_size = 0x3D900000UL,	/* dram-size; NOT verified hw */

	/* Framebuffer: mkadt + saved ADT m30lte-fbcon + M30_BOOTLOG + recovered.
	   NOT hardware-verified. pmsg ramoops 0x92400000/0x92404000 separate. */
	.fb_phys = 0xEC000000UL,	/* NOT verified hw; recovered template had 0 */
	.fb_size = 0x01400000UL,	/* NOT verified hw */
	.fb_w = 1080,
	.fb_h = 2340,
	.fb_stride = 1080 * 4,		/* 4320; stride=1080*4 per mkadt */
	/* fb_depth=32 (XNU boot_args) */

	/* GICv2 (arm,cortex-a15-gic; HAS_GIC_V2=1). NOT hardware-verified this run.
	   saved M30 ADT + mkadt + patch 0004. NOT invented. NOT GICv3! */
	.has_gic_v3 = 0,		/* M30 is GICv2; do not run GICv3 sysreg paths */
	.gicd_base = 0x12301000UL,	/* GICD; NOT verified hw; recovered template had 0 */
	.gicd_size = 0x00001000UL,
	.gicr_base = 0x12302000UL,	/* GICC (recovered 'gicr_base' slot=GICC for GICv2); NOT verified hw; not synthesizing GICv3 redistributor */
	.gicr_size = 0x00001000UL,	/* GICC size 0x1000 per mkadt */
	.vtimer_intid = 27,		/* PPI 11 -> GIC INTID 27; NOT verified hw */
	.ptimer_intid = 26,		/* physical timer PPI; NOT verified hw; recovered 26 */
	.sgi_intid = 1,			/* M30LTE_IPI_SGI=1; NOT verified hw */
	.timebase = 0,			/* CNTFRQ_EL0 UNRESOLVED; NOT 24000000 claimed verified; ARM_ARCH_TIMER */

	/* PSCI recovered template; NOT verified on M30. enable-method=psci in ADT. */
	.psci_version = 0x84000000UL,	/* NOT verified on M30 */
	.psci_cpu_on = 0xc4000003UL,
	.psci_cpu_off = 0x84000002UL,
	.psci_cpu_suspend = 0xc4000001UL,
	.psci_system_reset = 0x84000009UL,
	.psci_features = 0x8400000aUL,

	/* Storage: eMMC not UFS. samsung,dw-mshc. NOT hardware-verified. */
	.has_ufs = 0,			/* M30 eMMC not UFS */
	.ufs_base = 0, .ufs_size = 0,
	.emmc_base = 0x13500000UL,	/* NOT verified hw; recovered template had 0; mkadt+patch0402 */
	.emmc_size = 0x00002000UL,	/* NOT verified hw; mkadt 0x2000 */

	/* Restart/power: UNRESOLVED. NOT invented. patch0402 ALIVE=0x11cb0000 != restart. */
	.restart_reason = 0,		/* UNRESOLVED */
	.restart_magic = 0,		/* UNRESOLVED */
	.pshold = 0,			/* UNRESOLVED */

	/* CPU topology: Exynos7904 2x Cortex-A73 + 6x Cortex-A53; NOT hardware-verified. */
	.nr_cpus = 8,
	.nr_clusters = 2,
	.cluster0_cpus = 6,		/* A53 little */
	.cluster1_cpus = 2,		/* A73 big */
};

/* Position-independent accessor: no absolute pointer in .data. */
const struct device_config *m30_device(void)
{
	return &m30lte_config;
}

/* Loader gate: reject unresolved facts required for physical M30 boot. */
int m30lte_hardware_ready(const struct device_config *d, const char **why)
{
	const char *unresolved_why = d ? d->unresolved : "no device";
	(void)unresolved_why;
	if (!d) { if (why) *why = "no device_config"; return 0; }
	if (!d->hardware_verified) { if (why) *why = "hardware_verified=0; not physical M30 verified"; return 0; }
	if (d->phys_base != 0x80000000UL || d->mem_size == 0) { if (why) *why = "PHYS_BASE/MEM_SIZE unverified"; return 0; }
	if (d->fb_phys == 0 || d->gicd_base == 0 || d->gicr_base == 0) { if (why) *why = "FB/GIC unverified"; return 0; }
	if (d->restart_reason == 0 || d->pshold == 0) { if (why) *why = "restart/pshold unresolved"; return 0; }
	if (d->timebase == 0) { if (why) *why = "CNTFRQ_EL0 unresolved"; return 0; }
	if (d->emmc_base == 0) { if (why) *why = "eMMC unverified"; return 0; }
	/* unresolved list non-empty -> not ready */
	if (d->unresolved[0]) { if (why) *why = d->unresolved; return 0; }
	return 1;
}
