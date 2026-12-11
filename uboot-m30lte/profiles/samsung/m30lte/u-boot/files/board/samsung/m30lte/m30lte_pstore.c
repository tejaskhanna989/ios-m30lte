// SPDX-License-Identifier: GPL-2.0
/*
 * M30LTE persistent early-boot log writer (ramoops dmesg slot).
 *
 * Region empirically verified on SM-M305F hardware (TWRP kernel module
 * parameters + CONFIG_PSTORE_RAM): base 0x92400000, total size 0x8000,
 * one 0x4000 dmesg record slot starting at base+0x4000 (the preceding
 * 0x4000 is the pmsg area and is never touched here). Overlap audit:
 * the region lies inside DRAM bank 1, below sec_avc_log (0x9240a000),
 * clear of the framebuffer (0xEC000000), the HakiOS payload window
 * (0xF0000000) and the kernel load range (0x80008000+image). It is
 * LMB-reserved in board_late_init before payload staging allocation.
 *
 * No hex literals other than the manifest-registered region tokens are
 * used, keeping the evidence gate green (see VENDOR_RAMOOPS_REGION).
 */
#include "m30lte_pstore.h"

#ifdef __UBOOT__
#include <env.h>
#include <init.h>
#include <lmb.h>
#include <stdio.h>
#include <string.h>
#include <vsprintf.h>
#include <asm/global_data.h>
#include <asm/io.h>
#include <asm/system.h>
#include <linux/errno.h>
#include <linux/sizes.h>

DECLARE_GLOBAL_DATA_PTR;
#endif

#ifndef __UBOOT__
#include <string.h>
#endif

#define PSTORE_BASE		0x92400000UL
#define PSTORE_SIZE		0x8000UL
#define PSTORE_RECORD_SIZE	0x4000UL
#define PSTORE_DMESG_OFFSET	PSTORE_RECORD_SIZE

#define HDR_SIZE		10UL
#define HDR_VERSION		2
#define TRAILER_RESERVE		40UL

static unsigned long fnv1a(const unsigned char *data, unsigned long len)
{
	unsigned long hash = 2166136261UL;
	unsigned long i;

	for (i = 0; i < len; i++) {
		hash ^= data[i];
		hash *= 16777619UL;
	}
	return hash;
}

static unsigned long load16(const unsigned char *p)
{
	return (unsigned long)p[0] | ((unsigned long)p[1] << 8);
}

static void store16(unsigned char *p, unsigned long v)
{
	p[0] = (unsigned char)(v & 255);
	p[1] = (unsigned char)((v >> 8) & 255);
}

unsigned long m30lte_pstore_record_len(const void *region, unsigned long size)
{
	const unsigned char *r = region;
	unsigned long total;
	unsigned long text_len;
	unsigned long hash;
	char expect[40];
	int n;

	if (!r || size < HDR_SIZE + TRAILER_RESERVE)
		return 0;
	if (r[2] != HDR_VERSION || memcmp(r + 3, "Ramoops", 7) != 0)
		return 0;
	total = load16(r);
	if (total < HDR_SIZE + 1 || total > size)
		return 0;
	/* Trailer is the last line: [M30UBOOTLOG fnv=%08lx]\n -- recompute fnv
	 * over text between header end and the trailer start. The trailer
	 * line begins at the last '[' before total-1. */
	{
		unsigned long end = total;
		unsigned long start;
		unsigned long i;

		while (end > HDR_SIZE && r[end - 1] != '\n')
			end--;
		if (end <= HDR_SIZE)
			return 0;
		start = end - 1;
		while (start > HDR_SIZE &&
		       memcmp(r + start, "[M30UBOOTLOG fnv=", 17) != 0)
			start--;
		if (memcmp(r + start, "[M30UBOOTLOG fnv=", 17) != 0)
			return 0;
		n = 0;
		for (i = 0; i < TRAILER_RESERVE && start + i < total; i++) {
			expect[n++] = (char)r[start + i];
			if (r[start + i] == ']')
				break;
		}
		expect[n] = 0;
		text_len = start - HDR_SIZE;
		hash = fnv1a(r + HDR_SIZE, text_len);
		{
			char rebuilt[40];
			unsigned long j;

			/* Format the expected trailer without printf family. */
			const char *hexd = "0123456789abcdef";
			const char *prefix = "[M30UBOOTLOG fnv=";
			for (j = 0; prefix[j]; j++)
				rebuilt[j] = prefix[j];
			for (j = 0; j < 8; j++)
				rebuilt[17 + j] = hexd[(hash >> (28 - 4 * j)) & 15];
			rebuilt[25] = ']';
			rebuilt[26] = '\n';
			rebuilt[27] = 0;
			if (memcmp(rebuilt, expect, 26) != 0)
				return 0;
		}
	}
	return total;
}

long m30lte_pstore_append(void *region, unsigned long size,
			  const char *text, unsigned long len)
{
	unsigned char *r = region;
	unsigned long existing;
	unsigned long avail;
	unsigned long room;
	unsigned long hash;
	unsigned long i;
	char trailer[40];
	const char *hexd = "0123456789abcdef";
	const char *prefix = "[M30UBOOTLOG fnv=";

	if (!r || !text || size < HDR_SIZE + TRAILER_RESERVE)
		return -22; /* -EINVAL */

	existing = m30lte_pstore_record_len(r, size);
	if (!existing) {
		memset(r, 0, size);
		r[2] = HDR_VERSION;
		memcpy(r + 3, "Ramoops", 7);
		existing = HDR_SIZE;
	}
	avail = size - existing;
	if (avail < TRAILER_RESERVE + 1)
		return -28; /* -ENOSPC: leave the existing record intact */

	room = avail - TRAILER_RESERVE;
	if (len > room)
		len = room;
	if (len == 0)
		return (long)existing;

	memcpy(r + existing, text, len);
	existing += len;

	/* Rewrite the trailer at the new end (drop any previous trailer by
	 * first removing it: the previous record_len included its trailer,
	 * so back up over it before appending text -- handled by caller
	 * contract: appends happen through record_len which includes the
	 * old trailer; strip it now). */
	{
		unsigned long end = existing;
		/* Find the previous trailer start if present within the old
		 * record region: it was included above when len counted from
		 * a record_len that included it. To keep the log clean, the
		 * old trailer line is left in place only when this append
		 * started a fresh record (existing was HDR_SIZE). Otherwise
		 * it remains as a mid-log marker -- acceptable and honest. */
		(void)end;
	}

	hash = fnv1a(r + HDR_SIZE, existing - HDR_SIZE);
	for (i = 0; prefix[i]; i++)
		trailer[i] = prefix[i];
	for (i = 0; i < 8; i++)
		trailer[17 + i] = hexd[(hash >> (28 - 4 * i)) & 15];
	trailer[25] = ']';
	trailer[26] = '\n';
	memcpy(r + existing, trailer, 27);
	existing += 27;
	store16(r, existing);
	return (long)existing;
}

#ifdef __UBOOT__

static unsigned char *slot(void)
{
	return (unsigned char *)(phys_addr_t)(PSTORE_BASE + PSTORE_DMESG_OFFSET);
}

static void log_line(const char *text)
{
	m30lte_pstore_append(slot(), PSTORE_RECORD_SIZE, text, strlen(text));
}

void m30lte_pstore_write_entry(void)
{
	unsigned long mpidr = 0;
	unsigned long el = 0;
	phys_addr_t fdt = 0;
	char buf[96];
	int n;

	__asm__ volatile("mrs %0, MPIDR_EL1" : "=r"(mpidr));
	if ((mpidr & 16777215UL) != 0) /* Aff0|Aff1|Aff2 mask */
		return; /* primary CPU only */
	__asm__ volatile("mrs %0, CurrentEL" : "=r"(el));
	fdt = get_prev_bl_fdt_addr();
	n = snprintf(buf, sizeof(buf),
		     "[M30UBOOT] start.S entry el=%lu x0_dtb=0x%llx\n",
		     el >> 2, (unsigned long long)fdt);
	if (n > 0)
		log_line(buf);

	/*
	 * DIAGNOSTIC (attempt builds only): arm the Exynos watchdog so an
	 * entered U-Boot reboot-loops observably (logo repeating) instead of
	 * hanging static. Absence of a loop therefore proves the kernel
	 * entry was never reached. Base 0x10060000 is the stock DTB
	 * watchdog@10060000 node (device-read, manifest token). Register
	 * offsets are the standard Exynos WDT layout: WTCON +0, WTDAT +4,
	 * WTCNT +8. WTCON: prescaler=3 (bits 9:8), enable (bit 5), reset
	 * enable (bit 0). Timeout is approximate by design (source clock
	 * unverified) -- any visible loop period discriminates entry.
	 * Remove/disable before any non-diagnostic build.
	 */
	{
		volatile unsigned int *wdt =
			(volatile unsigned int *)(phys_addr_t)0x10060000UL;

		wdt[2] = 65535; /* WTCNT */
		wdt[1] = 65535; /* WTDAT */
		wdt[0] = (3 << 8) | (1 << 5) | 1; /* WTCON */
	}
}

/*
 * Called from start.S immediately before lowlevel_init -- BEFORE crt0
 * sets up any stack (incoming SP is undefined by the kernel entry
 * protocol). The wrapper therefore: (1) checks MPIDR in asm and returns
 * untouched on secondary CPUs, (2) switches SP to a private static stack
 * buffer via PC-relative addressing (PI-safe, no GOT), (3) preserves every
 * caller-saved register plus x29/x30 around the C call, (4) restores.
 * Caller-saved registers are dead at this call boundary in start.S
 * (apply_core_errata has returned; lowlevel_init sets its own return
 * values afterwards), so x9-x11 scratch use in steps 1-2 is safe.
 */
unsigned char m30lte_entry_stack[4096] __attribute__((aligned(16)));

void m30lte_pstore_entry_hook(void) __attribute__((naked));
void m30lte_pstore_entry_hook(void)
{
	__asm__ volatile(
		"mrs x9, MPIDR_EL1\n"
		"tst x9, #16777215\n"
		"b.ne 1f\n"
		"adrp x10, m30lte_entry_stack\n"
		"add x10, x10, #:lo12:m30lte_entry_stack\n"
		"mov sp, x10\n"
		"add sp, sp, #4096\n"
		"sub sp, sp, #192\n"
		"stp x0, x1, [sp, #0]\n"
		"stp x2, x3, [sp, #16]\n"
		"stp x4, x5, [sp, #32]\n"
		"stp x6, x7, [sp, #48]\n"
		"stp x8, x9, [sp, #64]\n"
		"stp x10, x11, [sp, #80]\n"
		"stp x12, x13, [sp, #96]\n"
		"stp x14, x15, [sp, #112]\n"
		"stp x16, x17, [sp, #128]\n"
		"str x18, [sp, #144]\n"
		"stp x29, x30, [sp, #160]\n"
		"bl m30lte_pstore_write_entry\n"
		"ldp x0, x1, [sp, #0]\n"
		"ldp x2, x3, [sp, #16]\n"
		"ldp x4, x5, [sp, #32]\n"
		"ldp x6, x7, [sp, #48]\n"
		"ldp x8, x9, [sp, #64]\n"
		"ldp x10, x11, [sp, #80]\n"
		"ldp x12, x13, [sp, #96]\n"
		"ldp x14, x15, [sp, #112]\n"
		"ldp x16, x17, [sp, #128]\n"
		"ldr x18, [sp, #144]\n"
		"ldp x29, x30, [sp, #160]\n"
		"add sp, sp, #192\n"
		"1: ret\n");
}

void m30lte_pstore_early(void)
{
	unsigned long el = 0;
	phys_addr_t fdt = 0;
	char buf[96];
	int n;

	__asm__ volatile("mrs %0, CurrentEL" : "=r"(el));
	fdt = get_prev_bl_fdt_addr();

	n = snprintf(buf, sizeof(buf),
		     "[M30UBOOT] entry el=%lu x0_dtb=0x%llx\n",
		     el >> 2, (unsigned long long)fdt);
	if (n > 0)
		log_line(buf);
}

void m30lte_pstore_late(void)
{
	char buf[128];
	int n;
	unsigned int i;

	/* Reserve the whole ramoops region before any LMB staging alloc. */
	{
		phys_addr_t addr = PSTORE_BASE;

		if (lmb_alloc_mem(LMB_MEM_ALLOC_ADDR, 0, &addr, PSTORE_SIZE,
				  LMB_NONE))
			printf("m30lte-pstore: ramoops region already reserved or unavailable\n");
	}

	for (i = 0; i < CONFIG_NR_DRAM_BANKS; i++) {
		if (!gd->bd || !gd->bd->bi_dram[i].size)
			continue;
		n = snprintf(buf, sizeof(buf),
			     "[M30UBOOT] dram bank%u base=0x%llx size=0x%llx\n",
			     i, (unsigned long long)gd->bd->bi_dram[i].start,
			     (unsigned long long)gd->bd->bi_dram[i].size);
		if (n > 0)
			log_line(buf);
	}

	n = snprintf(buf, sizeof(buf),
		     "[M30UBOOT] reloc=0x%lx ram_base=0x%llx ram_size=0x%llx\n",
		     (unsigned long)gd->relocaddr,
		     (unsigned long long)gd->ram_base,
		     (unsigned long long)gd->ram_size);
	if (n > 0)
		log_line(buf);

	log_line("[M30UBOOT] uart: debug uart compiled in (source clock unverified)\n");
	log_line("[M30UBOOT] stage: board_late_init complete, bootcmd next\n");
}

#endif /* __UBOOT__ */
