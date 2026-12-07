/*
 * Milestone 4: act as iBoot for xnu.
 *
 * mkpayload.py already resolved the kernel's chained fixups and built the
 * ADT, so this only has to: find the validated M30LTXNU payload in the ABL
 * ramdisk, copy the segments to phys_base + (vmaddr - virt_base), place the
 * ADT and boot_args behind the kernel, and jump to the entry point with the
 * MMU and caches off, x0 = boot_args (physical).
 *
 * All layout decisions are made by m30_payload_validate() in payload.h so the
 * same bounds/alignment/overlap checks run in host tests. Nothing here invents
 * a hardware value: the physical readiness gate refuses an unverified device
 * config unless M30_ALLOW_UNVERIFIED_BOOT is explicitly built in for a
 * read-only evidence run.
 */
#include <stdint.h>
#include "console.h"
#include "fdt.h"
#include "loader.h"
#include "device.h"
#include "payload.h"

/* pexpert/pexpert/arm64/boot.h in xnu-12377.121.6. */
#define BOOT_LINE_LENGTH	1024
#define PAGE_16K		0x4000UL

#ifndef M30_ALLOW_UNVERIFIED_BOOT
#define M30_ALLOW_UNVERIFIED_BOOT 0
#endif

/* pexpert/pexpert/arm64/boot.h, Revision/Version 2 */
struct boot_video {
	uint64_t v_baseAddr, v_display, v_rowBytes, v_width, v_height, v_depth;
};

struct boot_args {
	uint16_t Revision, Version;
	uint64_t virtBase, physBase, memSize, topOfKernelData;
	struct boot_video Video;
	uint32_t machineType;
	uint64_t deviceTreeP;
	uint32_t deviceTreeLength;
	char CommandLine[BOOT_LINE_LENGTH];
	uint64_t bootFlags, memSizeActual;
};

_Static_assert(__builtin_offsetof(struct payload, segs) == 0x448,
	       "payload header layout");
_Static_assert(__builtin_offsetof(struct boot_args, Video) == 40,
	       "boot_args layout");
_Static_assert(__builtin_offsetof(struct boot_args, CommandLine) == 108,
	       "boot_args layout");
_Static_assert(__builtin_offsetof(struct boot_args, bootFlags) == 1136,
	       "boot_args bootFlags offset (XNU CommandLine is 1024 bytes)");
_Static_assert(__builtin_offsetof(struct boot_args, memSizeActual) == 1144,
	       "boot_args memSizeActual offset");
_Static_assert(sizeof(struct boot_args) == 1152, "boot_args layout");

/*
 * Copy exactly n bytes. With the MMU off every access is Device memory, so
 * only issue 8-byte accesses when both ends are 8-byte aligned; otherwise fall
 * back to byte accesses. The previous version rounded n up to a whole number of
 * words and could write past the destination segment.
 */
static void copy_bytes(uintptr_t dst, uintptr_t src, uint64_t n)
{
	uint64_t i = 0;

	if (((dst | src) & 7u) == 0) {
		for (; i + 8 <= n; i += 8)
			*(volatile uint64_t *)(dst + i) =
				*(volatile const uint64_t *)(src + i);
	}
	for (; i < n; i++)
		*(volatile uint8_t *)(dst + i) =
			*(volatile const uint8_t *)(src + i);
}

static void zero_bytes(uintptr_t dst, uint64_t n)
{
	uint64_t i = 0;

	if ((dst & 7u) == 0) {
		for (; i + 8 <= n; i += 8)
			*(volatile uint64_t *)(dst + i) = 0;
	}
	for (; i < n; i++)
		*(volatile uint8_t *)(dst + i) = 0;
}

typedef void (*xnu_entry_t)(uint64_t boot_args_pa);

const char *loader_boot(uintptr_t dtb)
{
	uint64_t rd_start, rd_end, rd_len;
	struct payload_layout lay;
	const struct payload *p;
	const char *why;
	uintptr_t dst, adt_va;
	uint64_t pa_of_va_base;

	if (!fdt_chosen_u64(dtb, "linux,initrd-start", &rd_start) ||
	    !fdt_chosen_u64(dtb, "linux,initrd-end", &rd_end))
		return "no initrd in /chosen";
	if (rd_end <= rd_start)
		return "bad initrd range";
	rd_len = rd_end - rd_start;
	con_hex2("INITRD", "lo=", rd_start, "hi=", rd_end);

	p = (const struct payload *)(uintptr_t)rd_start;
	why = m30_payload_validate(p, rd_start, rd_len, &lay);
	if (why)
		return why;

	/*
	 * Physical readiness gate. The M30 values are explicitly unresolved
	 * (see shim/devices/m30lte.c). Refuse to hand off unless an evidence
	 * build opts in; the default build never claims a verified device.
	 */
	if (!m30lte_hardware_ready(dev, &why)) {
		con_str("UNVERIFIED", why ? why : "hardware config");
#if !M30_ALLOW_UNVERIFIED_BOOT
		return "refusing unverified hardware config";
#else
		con_str("OVERRIDE", "M30_ALLOW_UNVERIFIED_BOOT=1 read-only attempt");
#endif
	}

	pa_of_va_base = p->phys_base - p->virt_base;
	con_hex2("PHYS", "base=", p->phys_base, "size=", p->mem_size);
	con_hex("VIRT", p->virt_base);
	con_hex("ENTRY", p->entry_va);

	/* Copy every validated segment. */
	for (uint32_t i = 0; i < p->nsegs; i++) {
		const struct payload_seg *s = &p->segs[i];
		dst = (uintptr_t)(s->vmaddr + pa_of_va_base);
		copy_bytes(dst, (uintptr_t)(rd_start + s->file_off),
			   s->file_size);
		if (s->vmsize > s->file_size)
			zero_bytes(dst + s->file_size,
				   s->vmsize - s->file_size);
	}
	con_hex2("SEGS", "n=", p->nsegs, "end=", lay.kernel_end_pa);

	/* ADT, then boot_args, behind the kernel; everything below top is ours. */
	copy_bytes((uintptr_t)lay.adt_pa, (uintptr_t)(rd_start + p->adt_off),
		   p->adt_size);
	zero_bytes((uintptr_t)lay.bootargs_pa, PAGE_16K);

	volatile struct boot_args *ba =
		(volatile struct boot_args *)(uintptr_t)lay.bootargs_pa;
	ba->Revision = 2;
	ba->Version = 2;
	ba->virtBase = p->virt_base;
	ba->physBase = p->phys_base;
	ba->memSize = p->mem_size;
	ba->topOfKernelData = lay.top;
	ba->Video.v_baseAddr = dev->fb_phys;
	ba->Video.v_display = 1;
	ba->Video.v_rowBytes = dev->fb_stride;
	ba->Video.v_width = dev->fb_w;
	ba->Video.v_height = dev->fb_h;
	ba->Video.v_depth = 32;
	/* XNU reads deviceTreeP through its kernel VA alias. */
	adt_va = (uintptr_t)(p->virt_base + (lay.adt_pa - p->phys_base));
	ba->deviceTreeP = adt_va;
	ba->deviceTreeLength = (uint32_t)p->adt_size;
	/* CommandLine is 1024 bytes in XNU; the rest of the page is zero. */
	for (int i = 0; i < BOOT_LINE_LENGTH - 1 && p->cmdline[i]; i++)
		ba->CommandLine[i] = p->cmdline[i];
	ba->bootFlags = 0;
	ba->memSizeActual = p->mem_size;	/* 0 falls back to memSize */
	con_hex2("BOOTARG", "pa=", lay.bootargs_pa, "top=", lay.top);

	uintptr_t entry_pa = (uintptr_t)(p->entry_va + pa_of_va_base);
	con_hex("JUMP", entry_pa);
	con_str("XNU", "jumping (fbcon clears screen)");

	/*
	 * The handoff contract (start.S: EL1, MMU/D-cache off) means the writes
	 * above went straight to memory. Drop stale I-cache lines and order the
	 * writes before entering XNU. This does not modify SCTLR/TTBR/TCR/MAIR.
	 */
	__asm__ volatile("dsb sy; ic iallu; dsb sy; isb" ::: "memory");
	((xnu_entry_t)entry_pa)(lay.bootargs_pa);
	return "xnu returned";
}
