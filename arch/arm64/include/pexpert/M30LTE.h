/*
 * Samsung Galaxy M30 SM-M305F (m30lte): Exynos 7904 / S5E7904, Cortex-A53 + Cortex-A73, GICv2.
 *
 * A real XNU-12377 machine-configuration skeleton. Everything that can be checked from source +
 * preserved historical M30 records is set; every hardware value that is not verified for this exact
 * SM-M305F stays out or marked, see m30lte/PROVENANCE.md. NO claim this initializes on hardware.
 */
#ifndef _PEXPERT_ARM_M30LTE_H
#define _PEXPERT_ARM_M30LTE_H

#define NO_MONITOR                    1
#define NO_ECORE                      1

#define M30LTE                        1

/* Asymmetric cores: HISTORICAL 2x Cortex-A73 + 6x Cortex-A53; not re-measured on this machine. */
#define __ARM_AMP__                   1

#define ARM_ARCH_TIMER
#define __ARM_ARCH__                  8
#define __ARM_VMSA__                  8
#define __ARM_VFP__                   4
#define __ARM_COHERENT_CACHE__        1
#define __ARM_DEBUG__                 7
#define __ARM_PAN_AVAILABLE__         0
#define PLATFORM_PANIC_LOG_DISABLED   1

/* Interrupts: the machine has a GICv2 + CPU interface (GICC), NOT GICv3 (historical; pending
 * re-measurement); no GICv3 anywhere. GICv2 driver: osfmk/arm64/gic_v2_irq.c. */
#define HAS_GIC_V3                    0
#define GENERIC_GIC_V2_IRQ            1

/* Build-time CPMU placeholders only: this machine has no Apple CPMU; KPC/CPC not enabled;
 * hardware performance-counter counts are NOT claimed. Satisfies XNU's `#if CONFIG_CPU_COUNTERS`
 * structure checks on this target. */
#define CPMU_PMC_COUNT                8

/* CPU startup: PSCI on this machine NOT verified; the source path is enabled; single processor is
 * still what a real boot would have to choose; PSCI support on this machine is NOT verified. */
#define GENERIC_PSCI_SMP              1

/* MPIDR core-type field placeholders (build structure; which bit/cpu-type value this machine puts
 * here is UNKNOWN; BCM2837-style values copied as inert placeholders; no hardware claim). */
#define MPIDR_CORETYPE_SHIFT  (16)
#define MPIDR_CORETYPE_WIDTH  (3)
#define MPIDR_CORETYPE_MASK   ((1ULL << MPIDR_CORETYPE_WIDTH) - 1)
#define MPIDR_CORETYPE_ACC_E  (0ULL)
#define MPIDR_CORETYPE_ACC_P  (1ULL)
#define MPIDR_CORETYPE_ACC_M  (4ULL)

/* Architected timer: pinned XNU's GIC_INTID_VTIMER == 27 (matches historical M30LTE_VTIMER_INTID=27,
 * which is HISTORICAL not verified for this chain); physical PPI 26 historical; CNTFRQ_EL0 NOT read;
 * clock-frequency not verified. No invented values. */

/* Framebuffer: historical 0xec000000, 1080x2340, stride 4320, depth32; NOT verified for my chain;
 * loader m30lte [loader] fb-base; panel not verified. No framebuffer value asserted here. */

/* eMMC: historical 0x13500000; not verified; no eMMC here. */

/* Memory: no DRAM base/size, reserved, memSize, phys base, kernel_end, top; UNKNOWN. */

#endif /* _PEXPERT_ARM_M30LTE_H */
