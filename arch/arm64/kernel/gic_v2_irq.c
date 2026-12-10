/*
 * gic_v2_irq.c — GICv2 (GIC-400) interrupt controller + CPU interface, connected to XNU.
 *
 * Selected for the m30lte / Exynos 7904 machine (GENERIC_GIC_V2_IRQ). The machine has a GICv2
 * distributor + CPU interface (GICC), NOT a GICv3 redistributor (historical; pending re-measurement);
 * register OFFSETS are the GIC-400 architecture's, address/size values come from the device tree at
 * runtime, no M30 address is hard-coded. Historical reference: old-main XNU-8796
 * 0086-a5xelte-gicv2-platform (GIC-400 pe_init_fiq + ack/eoi + self-IPI); which parts hold on this
 * machine is NOT verified. No claim of hardware operation.
 */
#include <mach/mach_types.h>
#include <kern/debug.h>
#include <kern/simple_lock.h>
#include <os/atomic_private.h>
#include <arm/cpu_data_internal.h>
#include <arm/cpu_internal.h>
#include <arm/machine_cpu.h>
#include <arm/machine_routines.h>
#include <arm/rtclock.h>
#include <arm64/psci_smp.h>
#include <arm64/proc_reg.h>
#include <pexpert/pexpert.h>
#include <pexpert/device_tree.h>
#include <pexpert/arm64/board_config.h>

#if defined(GENERIC_GIC_V2_IRQ)

/* GIC-400 distributor register offsets */
#define GICD_CTLR               0x0000
#define GICD_TYPER              0x0004
#define GICD_IGROUPR(n)         (0x0080 + 4 * (n))
#define GICD_ISENABLER(n)       (0x0100 + 4 * (n))
#define GICD_ICENABLER(n)       (0x0180 + 4 * (n))
#define GICD_ICPENDR(n)         (0x0280 + 4 * (n))
#define GICD_ICACTIVER(n)       (0x0380 + 4 * (n))
#define GICD_CPENDSGIR(n)       (0x0F10 + 4 * (n))
#define GICD_IPRIORITYR(n)      (0x0400 + (n))
#define GICD_ITARGETSR(n)       (0x0800 + (n))
#define GICD_ICFGR(n)           (0x0C00 + 4 * (n))
#define GICD_SGIR               0x0F00

/* GIC-400 CPU interface register offsets */
#define GICC_CTLR               0x0000
#define GICC_PMR                0x0004
#define GICC_BPR                0x0008
#define GICC_IAR                0x000C
#define GICC_EOIR               0x0010
#define GICC_RPR                0x0014
#define GICC_HPPIR              0x0018
#define GICC_IIDR               0x00FC

#define GIC_INTID_VTIMER        27          /* EL1 virtual timer PPI; HISTORICAL M30LTE_VTIMER_INTID=27; pending verification */
#define GIC_INTID_SPI_MIN       32
#define GIC_INTID_SPURIOUS_MIN  1020
#define GIC_INTID_SPURIOUS_MOST 1023        /* 1020..1023: no interrupt */
#define GIC_SGI_SIGNAL          0           /* cpu_signal(): another processor wants this one's attention */
#define GIC_SGI_STOP            1           /* psci_smp_stop_here(): the system is going back to the boot loader */
#define GIC_IAR_INTID_MASK      0x3FF       /* GICv2 IAR bits [9:0]; SGI source CPU in [12:10]; historical patch uses 0x3FF */
#define GIC_PRIORITY_DEFAULT    0xa0

static vm_offset_t gicd_base;
static vm_offset_t gicc_base;
static int gicd_intid_most = GIC_INTID_SPI_MIN + 31;

static volatile int gic_v2_unhandled_count;
static volatile uint32_t gic_v2_last_unhandled;

static inline uint32_t
gic_read32(vm_offset_t addr)
{
	return *(volatile uint32_t *)addr;
}

static inline void
gic_write32(vm_offset_t addr, uint32_t value)
{
	*(volatile uint32_t *)addr = value;
}

static inline uint8_t
gic_read8(vm_offset_t addr)
{
	return *(volatile uint8_t *)addr;
}

static inline void
gic_write8(vm_offset_t addr, uint8_t value)
{
	*(volatile uint8_t *)addr = value;
}

static void
gic_mask(uint32_t intid)
{
	if (intid < GIC_INTID_SPURIOUS_MIN) {
		gic_write32(gicd_base + GICD_ICENABLER(intid / 32), 1u << (intid % 32));
	}
}

static void
gic_v2_irq_handler(__unused void *target, __unused void *refCon, __unused void *nub, __unused int source)
{
	for (;;) {
		uint32_t iar = gic_read32(gicc_base + GICC_IAR);
		uint32_t intid = iar & GIC_IAR_INTID_MASK;      /* SGI source CPU in [12:10], separate; intid [9:0] */
		if (intid >= GIC_INTID_SPURIOUS_MIN && intid <= GIC_INTID_SPURIOUS_MOST) {   /* can't test [12:10]; intid filter */
			break;
		}
		if (intid == GIC_INTID_VTIMER) {
			/* same sequence as the FIQ path in sleh_fiq() */
			getCpuDatap()->cpu_decrementer = -1; /* Large */
			rtclock_intr(TRUE);
		} else if (intid == GIC_SGI_SIGNAL) {
			cpu_signal_handler();
		} else if (intid == GIC_SGI_STOP) {
			/* comes back only if nobody has in fact asked for that */
			psci_smp_stop_here();
		} else if (intid >= GIC_INTID_SPI_MIN && intid < GIC_INTID_SPURIOUS_MIN) {
			/* a driver's once it attaches; none here yet: keep it from storming */
			gic_mask(intid);
			gic_v2_unhandled_count++;
			gic_v2_last_unhandled = intid;
		} else {
			gic_v2_unhandled_count++;
			gic_v2_last_unhandled = intid;
		}
		__builtin_arm_dsb(DSB_ISHST);
		gic_write32(gicc_base + GICC_EOIR, iar);        /* EOI gets IAR back, source bits and all */
		__builtin_arm_isb(ISB_SY);
	}
}

void gic_v2_irq_cpu_init(void);
void gic_v2_irq_cpu_init(void);

/* Per-CPU bring-up. */
void
gic_v2_irq_cpu_init(void)
{
	static boolean_t gicd_done = FALSE;     /* boot processor first; shared part once */

	if (!gicd_done) {
		DTEntry entry;
		void const *prop;
		unsigned int prop_size;

		if (SecureDTLookupEntry(NULL, "/arm-io/gic", &entry) != kSuccess ||
		    SecureDTGetProperty(entry, "reg", &prop, &prop_size) != kSuccess ||
		    prop_size < 4 * sizeof(uint64_t)) {
			panic("gicv2: no usable /arm-io/gic node in the device tree (reg: GICD offset+size, GICC offset+size)");
		}
		uint64_t const *reg = prop;
		uint64_t soc_base = pe_arm_get_soc_base_phys(), gicd_phys, gicc_phys, end;

		if (__builtin_add_overflow(soc_base, reg[0], &gicd_phys) ||
		    __builtin_add_overflow(gicd_phys, reg[1], &end) ||
		    __builtin_add_overflow(soc_base, reg[2], &gicc_phys) ||
		    __builtin_add_overflow(gicc_phys, reg[3], &end)) {
			panic("gicv2: the device tree's /arm-io/gic reg is unusable");
		}
		gicd_base = ml_io_map(gicd_phys, reg[1]);
		gicc_base = ml_io_map(gicc_phys, reg[3]);
		if (gicd_base == 0 || gicc_base == 0) {
			panic("gicv2: cannot map the distributor / CPU interface");
		}
		{
			uint32_t typer = gic_read32(gicd_base + GICD_TYPER), lines = typer & 0x1f, most = 32 * (lines + 1) - 1;

			gicd_intid_most = most < GIC_INTID_SPURIOUS_MIN - 1 ? (int)most : GIC_INTID_SPURIOUS_MIN - 1;
		}
		/* shared (distributor) bring-up, once */
		for (uint32_t i = 0; i < 32; i += 4) {
			gic_write32(gicd_base + GICD_IPRIORITYR(i), GIC_PRIORITY_DEFAULT * 0x01010101U);
		}
		/* SGIs + PPIs + all SPIs recorded: priorities; targets for SPIs to this CPU is per-CPU on GICv2;
		 * target registers for SPIs need a CPU number, left to verified board bring-up. */
		for (uint32_t i = 32; i < GIC_INTID_SPURIOUS_MIN; i += 4) {
			if (i < (uint32_t)gicd_intid_most) {
				gic_write32(gicd_base + GICD_IPRIORITYR(i), GIC_PRIORITY_DEFAULT * 0x01010101U);
			}
		}
		/* historical reference sets SGIs+PPIs group1 + SGI1; no group verification here; group left as found */
		gicd_done = TRUE;
	}

	/* per-CPU */
	{
		uint32_t mine = (1u << GIC_INTID_VTIMER) | (1u << GIC_SGI_SIGNAL) | (1u << GIC_SGI_STOP);

		/* disable everything first, then enable what XNU uses */
		gic_write32(gicd_base + GICD_ICENABLER(0), 0xffffffffu);   /* SGIs + PPIs disabled; re-enabled selectively */
		gic_write32(gicd_base + GICD_ISENABLER(0), mine);           /* virtual timer + signal + stop */

		/* per-CPU priorities for SGI + PPI */
		for (uint32_t i = 0; i < 32; i++) {
			gic_write8(gicd_base + GICD_IPRIORITYR(i), GIC_PRIORITY_DEFAULT);   /* per-CPU region on GICv2 */
		}

		/* CPU interface */
		gic_write32(gicc_base + GICC_PMR, 0xFF);    /* priority mask */
		gic_write32(gicc_base + GICC_BPR, 0);       /* binary point */
		gic_write32(gicc_base + GICC_CTLR, gic_read32(gicc_base + GICC_CTLR) | 1u);   /* enable */
		/* distributor enable */
		gic_write32(gicd_base + GICD_CTLR, gic_read32(gicd_base + GICD_CTLR) | 1u);
	}

	ml_install_interrupt_handler(NULL, 0, NULL, gic_v2_irq_handler, NULL);
	kprintf("gic: v2, distributor %p, CPU interface %p, virtual timer on PPI %d\n", (void *)gicd_base, (void *)gicc_base,
	    GIC_INTID_VTIMER);
}

/* The platform's half of cpu_signal(): interrupt that processor (GenericARMCPU::signalCPU()). */
void
gic_v2_irq_signal(uint32_t phys_id)
{
	/*
	 * GICD_SGIR: [3:0] INTID, [23:16] target CPU list, [25:24] target-list-filter. Aff0 of phys_id's
	 * numbering on this machine is UNVERIFIED (MPIDR encoding unknown); target one CPU in cluster by
	 * its Aff0 bit; GIC_SGI_SIGNAL as INTID. Hypothesis; not hardware-tested.
	 */
	uint32_t aff0 = phys_id & 0xff;
	uint32_t targets = (1u << (aff0 & 0xf)) << 16;
	__builtin_arm_dsb(DSB_ISHST);
	gic_write32(gicd_base + GICD_SGIR, targets | GIC_SGI_SIGNAL);
	__builtin_arm_isb(ISB_SY);
}


/* Finish any interrupt that this processor acknowledged but did not complete, mask everything, clear
 * what is pending. Used when control goes back, or a core leaves (mirrors gic_v3_irq_quiesce). */
void
gic_v2_irq_quiesce(void)
{
	if (gicd_base == 0) {
		return;         /* as early as this there is no interrupt */
	}
	/* SGI + PPI (this CPU's banked region) and shared peripherals */
	gic_write32(gicd_base + GICD_ICENABLER(0), 0xffffffffu);
	gic_write32(gicd_base + GICD_ICPENDR(0), 0xffffffffu);   /* clear pending SGI + PPI */
	gic_write32(gicd_base + GICD_ICACTIVER(0), 0xffffffffu); /* clear active SGI + PPI */
	for (uint32_t i = 0; i < 4; i++) {
		gic_write32(gicd_base + GICD_CPENDSGIR(i), 0xffffffffu);   /* clear pending SGI sources */
	}
	for (uint32_t i = GIC_INTID_SPI_MIN; i < (uint32_t)gicd_intid_most; i += 32) {
		uint32_t n = i / 32;

		gic_write32(gicd_base + GICD_ICENABLER(n), 0xffffffffu);
		gic_write32(gicd_base + GICD_ICPENDR(n), 0xffffffffu);
		gic_write32(gicd_base + GICD_ICACTIVER(n), 0xffffffffu);
	}
	__builtin_arm_dsb(DSB_ISHST);
}

/* This processor is leaving: nothing may be left that could interrupt it. */
void
gic_v2_irq_cpu_shutdown(void)
{
	if (gicd_base == 0) {
		return;
	}
	gic_write32(gicd_base + GICD_ICENABLER(0), 0xffffffffu);   /* mask per-CPU */
	gic_write32(gicd_base + GICD_ICPENDR(0), 0xffffffffu);    /* clear pending */
	gic_write32(gicd_base + GICD_ICACTIVER(0), 0xffffffffu);  /* clear active */
	for (uint32_t i = 0; i < 4; i++) {
		gic_write32(gicd_base + GICD_CPENDSGIR(i), 0xffffffffu);
	}
	if (gicc_base != 0) {
		gic_write32(gicc_base + GICC_CTLR, 0);                /* CPU interface off */
	}
	__builtin_arm_dsb(DSB_ISHST);
}

/* The order to stop, to another processor. */
void
gic_v2_irq_signal_stop(uint32_t phys_id)
{
	uint32_t aff0 = phys_id & 0xff;
	uint32_t targets = (1u << (aff0 & 0xf)) << 16;

	__builtin_arm_dsb(DSB_ISHST);
	gic_write32(gicd_base + GICD_SGIR, targets | GIC_SGI_STOP);
	__builtin_arm_isb(ISB_SY);
}

/* Sleeping boot CPU: only its own virtual timer let through (mirrors gic_v3 sleep). */
#define GIC_PRIORITY_SLEEP_TIMER        0x00
#define GIC_PRIORITY_SLEEP_MASK         0x40

void
gic_v2_irq_sleep_enter(void)
{
	gic_write8(gicd_base + GICD_IPRIORITYR(GIC_INTID_VTIMER), GIC_PRIORITY_SLEEP_TIMER);   /* per-CPU priority */
	__builtin_arm_dsb(DSB_SY);
	gic_write32(gicc_base + GICC_PMR, GIC_PRIORITY_SLEEP_MASK);
	__builtin_arm_isb(ISB_SY);
}

void
gic_v2_irq_sleep_exit(void)
{
	gic_write8(gicd_base + GICD_IPRIORITYR(GIC_INTID_VTIMER), GIC_PRIORITY_DEFAULT);
	__builtin_arm_dsb(DSB_SY);
	gic_write32(gicc_base + GICC_PMR, 0xff);
	__builtin_arm_isb(ISB_SY);
}

#endif /* GENERIC_GIC_V2_IRQ */
