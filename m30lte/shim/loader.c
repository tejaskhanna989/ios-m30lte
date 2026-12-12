/* SPDX-License-Identifier: GPL-2.0 */
/*
 * M30 direct-boot shim loader (freestanding, no U-Boot/UEFI services).
 *
 * Receives control from Samsung S-Boot as a Linux ARM64 Image: x0 = DTB
 * (selected by S-Boot from the image DTBH section), MMU off, EL2 expected.
 * Locates the XNUP payload inside the HKUB ramdisk (both located via the
 * DTB /chosen initrd properties S-Boot sets, falling back to the packager's
 * fixed ramdisk address), validates and copies the XNU kernelcache Mach-O
 * segments to their physical addresses, builds Apple boot_args + a minimal
 * ADT, and jumps to the kernel entry with x0 = boot_args PA (the exact
 * convention the HakiOS loader's physical handoff uses: MMU/caches left
 * as found, caches cleaned for the copied code).
 *
 * Diagnostics: direct MMIO writes to Exynos UART2 (0x13820000, divisor
 * from the unverified 26 MHz oscillator assumption) and a persistent
 * record in the device-verified ramoops dmesg slot (0x92404000).
 */
#include <stdint.h>
#include <stddef.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t phys_addr_t;

extern unsigned char shim_kernel_stack[65536];

/* --- tiny libc subset ------------------------------------------------- */
static void *memset(void *d, int c, size_t n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
static void *memcpy(void *d, const void *s, size_t n) { u8 *t = d; const u8 *p = s; while (n--) *t++ = *p++; return d; }
static int memcmp(const void *a, const void *b, size_t n) {
	const u8 *x = a, *y = b;
	for (; n; n--, x++, y++) if (*x != *y) return *x < *y ? -1 : 1;
	return 0;
}
static size_t strlen_(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
static int streq(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }

/* --- UART2 (Exynos S5P, 0x13820000; divisor math per upstream serial_s5p,
 *     source clock = declared 26 MHz oscillator, UNVERIFIED for UART2) -- */
#define UART2_BASE 0x13820000UL
static volatile u32 *uart_reg(unsigned off) { return (volatile u32 *)(uintptr_t)(UART2_BASE + off); }
static void uart_init(void)
{
	u32 val = 26000000U / 115200U; /* 225 */
	*uart_reg(0x08) = 0x03;        /* UFCON: FIFO enable + rx reset */
	*uart_reg(0x0c) = 0;           /* UMCON: no flow control */
	*uart_reg(0x00) = 0x03;        /* ULCON: 8N1 */
	*uart_reg(0x04) = 0x245;       /* UCON: polling, tx level (upstream init value) */
	*uart_reg(0x28) = val / 16 - 1;
	/* UDIVSLOT table (upstream serial_s5p): index val%16 = 1 -> 0x0080 */
	*(volatile u16 *)uart_reg(0x2c) = 0x0080;
}
static void uart_putc(char c)
{
	while (*uart_reg(0x18) & (1U << 24)) { /* UFSTAT tx FIFO full (S5P) */ }
	*uart_reg(0x20) = (u32)(unsigned char)c; /* UTXH */
}
static void uart_puts(const char *s) { while (*s) uart_putc(*s++); }

/* --- ramoops dmesg-slot log (device-verified region, see manifest) ---- */
#define PSTORE_SLOT_PA 0x92404000UL
#define PSTORE_SLOT_SIZE 0x4000UL
static char logbuf[8192];
static unsigned loglen;
static void log_putc(char c)
{
	if (loglen < sizeof(logbuf) - 1) {
		logbuf[loglen++] = c;
		logbuf[loglen] = 0;
	}
}
static void log_puts(const char *s) { while (*s) { log_putc(*s); uart_putc(*s); s++; } }
static void log_line(const char *s) { log_puts(s); log_puts("\n"); }
static unsigned long fnv1a(const unsigned char *p, unsigned long n)
{
	unsigned long h = 2166136261UL;
	while (n--) { h ^= *p++; h *= 16777619UL; }
	return h;
}
static void pstore_flush(void)
{
	unsigned char *slot = (unsigned char *)(uintptr_t)PSTORE_SLOT_PA;
	unsigned long total = 10 + loglen + 27;
	unsigned long h;
	unsigned long i;
	const char *hexd = "0123456789abcdef";
	char trailer[28];

	if (total > PSTORE_SLOT_SIZE)
		return;
	memset(slot, 0, total + 16 <= PSTORE_SLOT_SIZE ? total + 16 : PSTORE_SLOT_SIZE);
	slot[0] = (unsigned char)(total & 255);
	slot[1] = (unsigned char)((total >> 8) & 255);
	slot[2] = 2;
	memcpy(slot + 3, "Ramoops", 7);
	memcpy(slot + 10, logbuf, loglen);
	h = fnv1a((const unsigned char *)logbuf, loglen);
	memcpy(trailer, "[M30UBOOTLOG fnv=", 17);
	for (i = 0; i < 8; i++)
		trailer[17 + i] = hexd[(h >> (28 - 4 * i)) & 15];
	trailer[25] = ']';
	trailer[26] = '\n';
	trailer[27] = 0;
	memcpy(slot + 10 + loglen, trailer, 27);
}

/* --- FDT reader (minimal token walk) ---------------------------------- */
static u32 rd32be(const unsigned char *p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }

struct fdt_info {
	u64 bank_base, bank_size;
	u64 initrd_start, initrd_end;
	const unsigned char *strings;
	u32 off_struct, off_strings, size_strings;
	int addr_cells, size_cells;
};

static int fdt_parse(const unsigned char *fdt, struct fdt_info *fi)
{
	memset(fi, 0, sizeof(*fi));
	fi->addr_cells = 2;
	fi->size_cells = 1;
	if (!fdt || rd32be(fdt) != 0xd00dfeed)
		return -1;
	fi->off_struct = rd32be(fdt + 8);
	fi->off_strings = rd32be(fdt + 12);
	fi->size_strings = rd32be(fdt + 32);
	fi->strings = fdt + fi->off_strings;
	const unsigned char *p = fdt + fi->off_struct;
	const unsigned char *end = p + rd32be(fdt + 36);
	struct { const unsigned char *name; unsigned namelen; } stack[16];
	unsigned sp = 0;
	while (p < end) {
		u32 tok = rd32be(p); p += 4;
		if (tok == 9) break;
		if (tok == 4) continue;
		if (tok == 1) {
			const unsigned char *name = p;
			unsigned nlen = 0;
			while (p[nlen]) nlen++;
			p += (nlen + 4) & ~3u;
			if (sp >= 16) return -1;
			stack[sp].name = name; stack[sp].namelen = nlen;
			sp++;
			if (nlen == 14 && memcmp(name, "memory@80000000", 14) == 0 && fi->bank_base == 0) {
				/* reg read in prop pass below by flag */
			}
			continue;
		}
		if (tok == 2) { if (sp) sp--; continue; }
		if (tok != 3) return -1;
		{
			u32 len = rd32be(p), nameoff = rd32be(p + 4);
			const unsigned char *val = p + 8;
			const char *pname = (const char *)(fi->strings + nameoff);
			const unsigned char *node = sp ? stack[sp - 1].name : (const unsigned char *)"";
			unsigned nlen = sp ? stack[sp - 1].namelen : 0;
			int is_memory = (nlen >= 6 && memcmp(node, "memory", 6) == 0);
			int is_chosen = (nlen == 6 && memcmp(node, "chosen", 6) == 0);
			int is_root = (sp == 1);
			if (is_root && streq(pname, "#address-cells") && len >= 4)
				fi->addr_cells = (int)rd32be(val);
			if (is_root && streq(pname, "#size-cells") && len >= 4)
				fi->size_cells = (int)rd32be(val);
			if (is_memory && streq(pname, "reg") && fi->bank_base == 0 && len >= 8) {
				u64 base = 0, size = 0;
				unsigned i;
				for (i = 0; i < (unsigned)fi->addr_cells && 4 * i + 4 <= len; i++)
					base = (base << 32) | rd32be(val + 4 * i);
				for (i = 0; i < (unsigned)fi->size_cells && 4 * ((unsigned)fi->addr_cells + i) + 4 <= len; i++)
					size = (size << 32) | rd32be(val + 4 * ((unsigned)fi->addr_cells + i));
				fi->bank_base = base;
				fi->bank_size = size;
			}
			if (is_chosen && streq(pname, "linux,initrd-start") && len >= 4) {
				u64 v = 0; unsigned i;
				for (i = 0; i < (unsigned)fi->addr_cells && 4 * i + 4 <= len; i++)
					v = (v << 32) | rd32be(val + 4 * i);
				fi->initrd_start = v;
			}
			if (is_chosen && streq(pname, "linux,initrd-end") && len >= 4) {
				u64 v = 0; unsigned i;
				for (i = 0; i < (unsigned)fi->addr_cells && 4 * i + 4 <= len; i++)
					v = (v << 32) | rd32be(val + 4 * i);
				fi->initrd_end = v;
			}
			p = val + ((len + 3) & ~3u);
		}
	}
	return fi->bank_base ? 0 : -1;
}

/* --- payload structures (format specs from the HakiOS loader) --------- */
struct boot_video { u64 v_baseAddr, v_display, v_rowBytes, v_width, v_height, v_depth; };
struct boot_args {
	u16 revision, version;
	u64 virtBase, physBase, memSize, topOfKernelData;
	struct boot_video video;
	u32 machineType;
	u64 deviceTreeP;
	u32 deviceTreeLength;
	char commandLine[1024];
	u64 bootFlags, memSizeActual;
};
struct mach_header_64 { u32 magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, reserved; };
struct segment_command_64 {
	u32 cmd, cmdsize; char segname[16];
	u64 vmaddr, vmsize, fileoff, filesize;
	u32 maxprot, initprot, nsects, flags;
};

#define KERNEL_VIRT_BASE 0xFFFFFFF004000000ULL
#define KERNEL_LINK_OFFSET 0x3000000ULL
#define PAGE_16K 0x4000ULL
#define PANIC_RESERVE 0x100000ULL

static int fail(const char *msg)
{
	log_line(msg);
	pstore_flush();
	for (;;) { __asm__ volatile("wfe"); }
	return -1;
}

/* ADT writer (Apple format: node = u32 nProps, u32 nChildren, props, children;
 * prop = char name[32], u32 len, value padded to 4). */
struct adt_writer { unsigned char *cur, *end; u32 *counts[16]; int depth; int overflow; };
static u32 adt_spare[2];
static int adt_room(struct adt_writer *w, unsigned long n)
{
	if (!w->overflow && w->end && (u64)(w->end - w->cur) < n) w->overflow = 1;
	return !w->overflow;
}
static void adt_prop(struct adt_writer *w, const char *name, const void *data, u32 len)
{
	if (!adt_room(w, 36 + ((len + 3) & ~3u))) return;
	memset(w->cur, 0, 32);
	memcpy(w->cur, name, strlen_(name));
	*(u32 *)(w->cur + 32) = len;
	memset(w->cur + 36, 0, (len + 3) & ~3u);
	memcpy(w->cur + 36, data, len);
	w->cur += 36 + ((len + 3) & ~3u);
	w->counts[w->depth - 1][0]++;
}
static void adt_prop_str(struct adt_writer *w, const char *name, const char *v)
{ adt_prop(w, name, v, (u32)strlen_(v) + 1); }
static void adt_begin(struct adt_writer *w, const char *name)
{
	if (w->depth > 0) w->counts[w->depth - 1][1]++;
	if (!adt_room(w, 8)) { w->counts[w->depth++] = adt_spare; return; }
	w->counts[w->depth++] = (u32 *)w->cur;
	memset(w->cur, 0, 8);
	w->cur += 8;
	adt_prop_str(w, "name", name);
}
static void adt_end(struct adt_writer *w) { w->depth--; }

void shim_main(const void *dtb_ptr);
void shim_main(const void *dtb_ptr)
{
	struct fdt_info fi;
	const unsigned char *ramdisk;
	unsigned long ramdisk_size;
	const unsigned char *xnup;
	const unsigned char *kernel = 0, *kramdisk = 0, *adt_blob = 0;
	unsigned long kernel_size = 0, kramdisk_size = 0, adt_size = 0;
	const char *payload_cmdline = "";
	unsigned long payload_memsize = 0;
	u64 phys_base, slide, win_size, kern_hi, top, dt_pa, ba_pa, entry_pa = 0;
	u64 vm_lo = ~0ULL, vm_hi = 0;
	const unsigned char *pstore_slot = (const unsigned char *)(uintptr_t)PSTORE_SLOT_PA;
	(void)pstore_slot;

	uart_init();
	log_line("[shim] entry");
	if (fdt_parse(dtb_ptr, &fi) != 0) {
		fail("[shim] FAIL: no DTB/memory from x0");
		return;
	}
	log_line("[shim] dtb parsed");

	/* Locate ramdisk: DTB initrd props (S-Boot sets them for the boot
	 * image it loaded), else the packager's fixed address. */
	if (fi.initrd_start && fi.initrd_end > fi.initrd_start) {
		ramdisk = (const unsigned char *)(uintptr_t)fi.initrd_start;
		ramdisk_size = (unsigned long)(fi.initrd_end - fi.initrd_start);
	} else {
		ramdisk = (const unsigned char *)(uintptr_t)0x11000000UL;
		ramdisk_size = 0x4000000UL; /* bounded scan window; HKUB header validates */
	}
	/* HKUB: header 16 B, entries 32 B, bodies 4 KiB aligned. Find "payload". */
	if (memcmp(ramdisk, "HKUB", 4) != 0) {
		fail("[shim] FAIL: no HKUB at ramdisk address");
		return;
	}
	{
		u32 hkub_count = *(const u32 *)(ramdisk + 8);
		u32 i;
		xnup = 0;
		for (i = 0; i < hkub_count && i < 16; i++) {
			const unsigned char *e = ramdisk + 16 + 32 * i;
			u32 off = *(const u32 *)(e + 16);
			u32 sz = *(const u32 *)(e + 20);
			if (memcmp(e, "payload", 7) == 0 && off + sz <= ramdisk_size) {
				xnup = ramdisk + off;
				break;
			}
		}
		if (!xnup) {
			fail("[shim] FAIL: no payload entry in HKUB");
			return;
		}
	}
	/* XNUP: header {magic,size}; entries {name[16],size,reserved} + data pad16. */
	if (*(const u32 *)xnup != 0x50554E58u) {
		fail("[shim] FAIL: payload is not XNUP");
		return;
	}
	{
		u32 total = *(const u32 *)(xnup + 4);
		const unsigned char *q = xnup + 8;
		const unsigned char *qend = xnup + 8 + total;
		while ((u64)(qend - q) >= 24) {
			const char *name = (const char *)q;
			u32 sz = *(const u32 *)(q + 16);
			const unsigned char *data = q + 24;
			if (!q[0]) break;
			if ((u64)(qend - data) < sz) { fail("[shim] FAIL: payload entry overrun"); return; }
			if (streq(name, "kernel")) { kernel = data; kernel_size = sz; }
			else if (streq(name, "ramdisk")) { kramdisk = data; kramdisk_size = sz; }
			else if (streq(name, "cmdline")) { payload_cmdline = (const char *)data; }
			else if (streq(name, "adt")) { adt_blob = data; adt_size = sz; }
			else if (streq(name, "memsize")) {
				unsigned long v = 0; const char *c = (const char *)data;
				while (*c >= '0' && *c <= '9') { v = v * 10 + (unsigned)(*c - '0'); c++; }
				payload_memsize = v;
			}
			q = data + ((sz + 15) & ~15u);
		}
	}
	if (!kernel) {
		fail("[shim] FAIL: no kernel entry in XNUP");
		return;
	}
	log_line("[shim] payload parsed");

	/* Validate + lay out the Mach-O (bounds-checked, segment checks). */
	{
		const struct mach_header_64 *mh = (const struct mach_header_64 *)kernel;
		u64 at = sizeof(*mh);
		u64 end;
		u32 i;
		if (kernel_size < sizeof(*mh) || mh->magic != 0xFEEDFACFu) {
			fail("[shim] FAIL: kernel is not a 64-bit Mach-O");
			return;
		}
		end = at + mh->sizeofcmds;
		if (end > kernel_size) {
			fail("[shim] FAIL: load commands overrun kernel image");
			return;
		}
		for (i = 0; i < mh->ncmds; i++) {
			const unsigned char *lc = kernel + at;
			u32 cmd = *(const u32 *)lc, cmdsize = *(const u32 *)(lc + 4);
			if (cmdsize < 8 || (cmdsize & 7) || at + cmdsize > end) {
				fail("[shim] FAIL: bad load command size");
				return;
			}
			if (cmd == 0x19) { /* LC_SEGMENT_64 */
				const struct segment_command_64 *sg = (const struct segment_command_64 *)lc;
				if (cmdsize < sizeof(*sg) || sg->filesize > sg->vmsize ||
				    sg->fileoff > kernel_size || sg->filesize > kernel_size - sg->fileoff ||
				    sg->vmaddr + sg->vmsize < sg->vmaddr) {
					fail("[shim] FAIL: segment outside kernel image");
					return;
				}
				if (sg->vmsize) {
					if (sg->vmaddr < vm_lo) vm_lo = sg->vmaddr;
					if (sg->vmaddr + sg->vmsize > vm_hi) vm_hi = sg->vmaddr + sg->vmsize;
				}
			} else if (cmd == 0x5) { /* LC_UNIXTHREAD: pc at +16 + 32*8 */
				if (cmdsize < 16 + 33 * 8) {
					fail("[shim] FAIL: unixthread command too short");
					return;
				}
				entry_pa = *(const u64 *)(lc + 16 + 32 * 8);
			}
			at += cmdsize;
		}
		if (!vm_hi || !entry_pa || entry_pa < vm_lo || entry_pa >= vm_hi ||
		    vm_lo < KERNEL_VIRT_BASE + 0x3000000ULL) {
			fail("[shim] FAIL: kernel entry outside segments");
			return;
		}
	}
	log_line("[shim] kernel layout ok");

	/* Window: first DRAM bank from DTB, 32 MiB aligned base. */
	phys_base = fi.bank_base & ~0x1FFFFFFULL;
	win_size = fi.bank_base + fi.bank_size - phys_base;
	slide = phys_base - KERNEL_VIRT_BASE;
	{
		u64 kern_lo = vm_lo + slide;
		u64 rd_pa, rd_size, dt_pa, ba_pa2;
		const struct mach_header_64 *mh = (const struct mach_header_64 *)kernel;
		u64 at = sizeof(*mh);
		u32 i;
		(void)kern_lo;
		kern_hi = (vm_hi + slide + PAGE_16K - 1) & ~(PAGE_16K - 1);
		rd_pa = kern_hi;
		rd_size = (kramdisk_size + PAGE_16K - 1) & ~(PAGE_16K - 1);
		dt_pa = rd_pa + rd_size;
		ba_pa2 = dt_pa + 0x10000;
		top = ba_pa2 + PAGE_16K;
		if (win_size < (top - phys_base) + 0x4000000ULL) {
			fail("[shim] FAIL: not enough contiguous RAM");
			return;
		}
		/* Copy segments to vmaddr+slide. */
		for (i = 0; i < mh->ncmds; i++) {
			const unsigned char *lc = kernel + at;
			u32 cmd = *(const u32 *)lc, cmdsize = *(const u32 *)(lc + 4);
			if (cmd == 0x19) {
				const struct segment_command_64 *sg = (const struct segment_command_64 *)lc;
				if (sg->vmsize) {
					memset((void *)(uintptr_t)(sg->vmaddr + slide), 0, (size_t)sg->vmsize);
					memcpy((void *)(uintptr_t)(sg->vmaddr + slide), kernel + sg->fileoff, (size_t)sg->filesize);
				}
			}
			at += cmdsize;
		}
		if (kramdisk && kramdisk_size) {
			memset((void *)(uintptr_t)rd_pa, 0, (size_t)rd_size);
			memcpy((void *)(uintptr_t)rd_pa, kramdisk, (size_t)kramdisk_size);
		}
		log_line("[shim] kernel+ramdisk loaded");

		/* Command line shared by boot_args and the ADT chosen node. */
		static char shim_cmdline[1024];
		{
			const char *parts[2] = { "debug=0x8 serial=3 cpus=1 ", payload_cmdline };
			unsigned n = 0;
			int pi2;
			for (pi2 = 0; pi2 < 2; pi2++) {
				const char *c = parts[pi2];
				for (; *c && n < 1023; c++)
					shim_cmdline[n++] = *c;
			}
			shim_cmdline[n] = 0;
		}

		/* ADT: payload-provided blob wins; else minimal built-in tree. */
		{
			u64 dt_len;
			if (adt_blob && adt_size) {
				memcpy((void *)(uintptr_t)dt_pa, adt_blob, adt_size);
				dt_len = adt_size;
			} else {
				struct adt_writer w;
				static const unsigned char zero_seed[256] = { 0 };
				w.base = w.cur = (unsigned char *)(uintptr_t)dt_pa;
				w.end = w.cur + 0x10000;
				w.depth = 0; w.overflow = 0;
				adt_begin(&w, "device-tree");
				adt_prop_str(&w, "compatible", "m30lte");
				adt_begin(&w, "chosen");
				adt_prop_str(&w, "boot-args", shim_cmdline);
				adt_prop(&w, "random-seed", zero_seed, sizeof(zero_seed));
				adt_prop_str(&w, "darwin-board", "m30lte");
				adt_end(&w);
				adt_begin(&w, "arm-io");
				adt_prop_str(&w, "name", "arm-io");
				adt_end(&w);
				adt_begin(&w, "cpus");
				adt_prop_str(&w, "name", "cpus");
				adt_begin(&w, "cpu@0");
				adt_prop_str(&w, "name", "cpu");
				adt_prop_str(&w, "state", "running");
				adt_end(&w);
				adt_end(&w);
				adt_end(&w);
				if (w.overflow) {
					fail("[shim] FAIL: minimal ADT overflow");
					return;
				}
				dt_len = (u64)(w.cur - w.base);
			}
			/* boot_args */
			ba_pa = ba_pa2;
			{
				struct boot_args *ba = (struct boot_args *)(uintptr_t)ba_pa;
				unsigned n = 0;
				const char *c;
				memset(ba, 0, sizeof(*ba));
				ba->revision = 2;
				ba->version = 2;
				ba->virtBase = KERNEL_VIRT_BASE;
				ba->physBase = phys_base;
				ba->memSize = win_size - PANIC_RESERVE;
				ba->memSizeActual = win_size - PANIC_RESERVE;
				if (payload_memsize && payload_memsize >= top - phys_base &&
				    payload_memsize <= win_size - PANIC_RESERVE) {
					ba->memSize = payload_memsize;
					ba->memSizeActual = payload_memsize;
				}
				ba->topOfKernelData = top;
				ba->machineType = 0;
				ba->deviceTreeP = dt_pa - slide;
				ba->deviceTreeLength = (u32)dt_len;
				for (c = shim_cmdline; *c && n < 1023; c++) ba->commandLine[n++] = *c;
				ba->commandLine[n] = 0;
				log_line("[shim] boot_args ready");
				pstore_flush();
				/* Clean caches for copied code/data, then jump (physical
				 * handoff: MMU state left as found, per loader convention). */
				{
					u64 addr, endaddr = kern_hi;
					for (addr = vm_lo + slide; addr < endaddr; addr += 64) {
						__asm__ volatile("dc cvac, %0" :: "r"(addr));
					}
					__asm__ volatile("dsb sy\n\tic iallu\n\tisb" ::: "memory");
				}
				{
					u64 entry = entry_pa + slide;
					__asm__ volatile(
						"msr daifset, #0xf\n"
						"mov x0, %1\n"
						"br %0\n"
						: : "r"(entry), "r"(ba_pa) : "x0");
				}
			}
		}
	}
	fail("[shim] FAIL: unreachable");
}
