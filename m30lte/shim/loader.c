/* SPDX-License-Identifier: GPL-2.0 */
/*
 * M30 direct-boot shim loader (freestanding, no U-Boot/UEFI services).
 *
 * Receives control from Samsung S-Boot as a Linux ARM64 Image: x0 = DTB
 * (selected by S-Boot from the image DTBH section), MMU off, EL2 expected.
 * Locates the XNUP payload v68-style: appended inside the kernel slot at
 * a fixed offset past the shim image and found by scanning from the
 * actual load base (PC-relative, no initrd assumption); the HKUB ramdisk
 * path (DTB /chosen initrd props, else the fixed ramdisk address) is kept
 * only as a fallback. Validates and copies the XNU kernelcache Mach-O
 * segments to their physical addresses, builds Apple boot_args + ADT
 * (converting the actual M30 DTB: memory, CPUs, GIC, UART, timer), and
 * jumps to the kernel entry with x0 = boot_args PA (the HakiOS loader's
 * physical-handoff convention: MMU/caches left as found, caches cleaned).
 *
 * Diagnostics: UART2 MMIO console (divisor from the unverified 26 MHz
 * oscillator assumption, per upstream serial_s5p math), ramoops dmesg-slot
 * log (device-verified region). No watchdog is armed anywhere on the
 * boot path (v68 deliberately removed its unverified watchdog poke).
 */
#include <stdint.h>
#include <stddef.h>

/* MMIO bases: Exynos defaults; QEMU virt build overrides via -D. */
#ifndef SHIM_FB_BASE
#define SHIM_FB_BASE 0xec000000UL
#endif
#ifndef SHIM_UART_BASE
#define SHIM_UART_BASE 0x13820000UL
#endif
#ifndef SHIM_DECON_BASE
#define SHIM_DECON_BASE 0x14860070UL
#endif
#ifndef SHIM_OBS_MPIDR
#define SHIM_OBS_MPIDR 0x101
#endif
#ifndef SHIM_PMU
#define SHIM_PMU 1
#endif
/* Observer core is diagnostic-only: default OFF on device so it can never
 * occupy a core the kernel's SMP wants to start. QEMU CI defines 1. */
#ifndef SHIM_OBSERVER
#define SHIM_OBSERVER 0
#endif

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t phys_addr_t;

__attribute__((aligned(16))) unsigned char shim_kernel_stack[65536];

/* A73 handoff globals (entry.S a73_start trampoline reads these). */
__attribute__((used)) u64 a73_entry_pa, a73_boot_args, a73_alive;
extern unsigned char __return_stub_start[];
extern unsigned char __return_stub_end[];
extern unsigned char stub_stack_top[];
extern unsigned char stub_text_lo[];
extern unsigned char stub_text_hi[];
extern unsigned char stub_fb_base[];
extern unsigned char stub_pstore[];
__attribute__((used)) u64 observer_alive;
__attribute__((aligned(16))) unsigned char observer_stack[16384]; /* asm-referenced, like shim_kernel_stack */
static u64 g_live_pa;
static u64 g_trace_va;

#define PSCI_VERSION_fn 0x84000000UL
#define PSCI_CPU_ON_fn  0xC4000003UL
#define PSCI_CPU_OFF_fn 0x84000002UL
#define PMU_BASE_ADDR   0x11c80000UL

static u64 smc_call(u64 fn, u64 a1, u64 a2, u64 a3)
{
	register u64 x0 __asm__("x0") = fn;
	register u64 x1 __asm__("x1") = a1;
	register u64 x2 __asm__("x2") = a2;
	register u64 x3 __asm__("x3") = a3;
#ifdef SHIM_PSCI_HVC
	__asm__ volatile("hvc #0" : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3)
#else
	__asm__ volatile("smc #0" : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3)
#endif
		: : "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "memory");
	return x0;
}
static u32 rd32_at(u64 a) { return *(volatile u32 *)(uintptr_t)a; }
static void wr32_at(u64 a, u32 v)
{
	*(volatile u32 *)(uintptr_t)a = v;
	__asm__ volatile("dsb sy" ::: "memory");
}
static void rmw32_at(u64 a, u32 mask, u32 val) { wr32_at(a, (rd32_at(a) & ~mask) | (val & mask)); }
static void delay_ms(u64 ms)
{
	u64 f, t0, t;
	__asm__ volatile("mrs %0, cntfrq_el0" : "=r"(f));
	__asm__ volatile("isb; mrs %0, cntpct_el0" : "=r"(t0));
	do {
		__asm__ volatile("isb; mrs %0, cntpct_el0" : "=r"(t));
	} while (t - t0 < f / 1000 * ms);
}
/* Exynos7885/7904 PMUCAL core power-on (A40-proven sequence). */
static void pmu_core_on_a73(void)
{
#if SHIM_PMU
	wr32_at(0x10900820UL, 0xFFFFFFFFu);                    /* CLUSTER0_SHORTSTOP */
	rmw32_at(PMU_BASE_ADDR + 0x2488, 1u << 4, 1u << 4);    /* SEQUENCER_OPTION */
	rmw32_at(PMU_BASE_ADDR + 0x2488, 1u << 0, 0);
	rmw32_at(PMU_BASE_ADDR + 0x2000, 0xF, 0xF);            /* CPU0_CONFIGURATION */
#endif
}

/* --- tiny libc subset ------------------------------------------------- */
static void *memset(void *d, int c, size_t n) { u8 *p = d; while (n--) *p++ = (u8)c; return d; }
static void *memcpy(void *d, const void *s, size_t n) { u8 *t = d; const u8 *p = s; while (n--) *t++ = *p++; return d; }
/* Clean dirty D-cache lines by VA over a physical range (M20 donor
 * clean_bytes form). S-Boot hands over with the D-cache on (proven
 * SCTLR_EL1 0x30C5183E on Exynos 7904), so lines it dirtied for our
 * kernel/DTB/boot_args addresses can write back over what we copied
 * once XNU turns caches on. With the MMU off the VA is the PA. */
static void clean_range(u64 start, u64 end)
{
	u64 ctr, line, p;
	__asm__ volatile("mrs %0, ctr_el0" : "=r"(ctr));
	line = 4ULL << ((ctr >> 16) & 0xf);
	for (p = start & ~(line - 1); p < end; p += line)
		__asm__ volatile("dc cvac, %0" : : "r"(p) : "memory");
	__asm__ volatile("dsb sy" ::: "memory");
}
static int memcmp(const void *a, const void *b, size_t n) {
	const u8 *x = a, *y = b;
	for (; n; n--, x++, y++) if (*x != *y) return *x < *y ? -1 : 1;
	return 0;
}
static size_t strlen_(const char *s) { size_t n = 0; while (s[n]) n++; return n; }static int streq(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }
static int contains(const char *hay, const char *needle)
{
	size_t nl = strlen_(needle), i;
	if (!nl) return 1;
	for (; *hay; hay++) {
		for (i = 0; i < nl && hay[i] == needle[i]; i++) {}
		if (i == nl) return 1;
	}
	return 0;
}

/* --- UART2 (Exynos S5P, 0x13820000) ----------------------------------- */
#define UART2_BASE SHIM_UART_BASE
static volatile u32 *uart_reg(unsigned off) { return (volatile u32 *)(uintptr_t)(UART2_BASE + off); }
static int uart_ready;
static void uart_init(void)
{
	u32 val = 26000000U / 115200U;
	if (!SHIM_UART_BASE)
		return;
	*uart_reg(0x08) = 0x03;
	*uart_reg(0x0c) = 0;
	*uart_reg(0x00) = 0x03;
	*uart_reg(0x04) = 0x245;
	*uart_reg(0x28) = val / 16 - 1;
	*(volatile u16 *)uart_reg(0x2c) = 0x0080; /* UDIVSLOT[1], upstream table */
	uart_ready = 1;
}
static void uart_putc(char c)
{
	/* Bounded poll: a gated UART clock must never hang early boot. */
	unsigned polls = 100000U;
	while (polls-- && (*uart_reg(0x18) & (1U << 24))) {}
	if (!polls) return;
	*uart_reg(0x20) = (u32)(unsigned char)c;
}

/* --- ramoops dmesg-slot log ------------------------------------------- */
#define PSTORE_SLOT_PA 0x92404000UL
#define PSTORE_SLOT_SIZE 0x4000UL
/* Kernel-slot payload offset; MUST match packager PAYLOAD_SLOT_OFFSET. */
#define PAYLOAD_SLOT_OFFSET 0x20000UL
static char logbuf[8192];
static unsigned loglen;
static __attribute__((noinline)) void log_putc(char c)
{
	if (loglen < sizeof(logbuf) - 1) {
		logbuf[loglen++] = c;
		logbuf[loglen] = 0;
	}
}
static __attribute__((noinline)) void log_puts(const char *s) { while (*s) { log_putc(*s); if (uart_ready) uart_putc(*s); s++; } }
static __attribute__((noinline)) void log_line(const char *s) { log_puts(s); log_puts("\n"); }
/* "label 0123456789ABCDEF" (M20 donor hero_fb_hex form) without library
 * helpers: keeps return codes and MPIDR/MIDR in the readable log. */
static __attribute__((noinline)) void log_hex(const char *label, u64 value)
{
	static const char hexd[] = "0123456789abcdef";
	char line[40];
	unsigned n = 0;
	while (label[n] && n < 20) { line[n] = label[n]; ++n; }
	line[n++] = ' ';
	for (int shift = 60; shift >= 0; shift -= 4)
		line[n++] = hexd[(unsigned)(value >> shift) & 15U];
	line[n] = 0;
	log_line(line);
}
static unsigned long fnv1a(const unsigned char *p, unsigned long n)
{
	unsigned long h = 2166136261UL;
	while (n--) { h ^= *p++; h *= 16777619UL; }
	return h;
}
static void pstore_flush(void)
{
	/* Opaque materialization: prevents the compiler from factoring the
	 * constant destination into pooled symbol-difference constants
	 * (.rodata.cst8 ABS64 entries), which break position independence. */
	unsigned long slot_v = PSTORE_SLOT_PA;
	__asm__ volatile("" : "+r"(slot_v));
	volatile u32 *hdr = (volatile u32 *)(uintptr_t)slot_v;
	volatile u8 *data = (volatile u8 *)(uintptr_t)(slot_v + 12U);
	/* The zone order is not certain on M30's TWRP (pmsg may be the first
	 * record instead of the second): mirror the same record at
	 * mem_address too. One of the two is the pmsg zone. */
	volatile u32 *hdr2 = (volatile u32 *)(uintptr_t)(slot_v - 0x4000UL);
	volatile u8 *data2 = (volatile u8 *)(uintptr_t)(slot_v - 0x4000UL + 12U);
	unsigned long total = loglen + 27;
	unsigned long h, i;
	static const char hexd[] = "0123456789abcdef";
	char trailer[28];

	if (total > PSTORE_SLOT_SIZE - 12U)
		return;
	/* TWRP's ramoops pmsg persistent_ram_buffer (M20 donor proven):
	 * sig "DBGC", start, size, then the data. Read back with
	 * `cat /sys/fs/pstore/pmsg-ramoops-0` after the reset, no photo. */
	hdr[0] = 0x43474244U; /* "DBGC" */
	hdr[1] = 0;
	for (i = 0; i < loglen; i++) data[i] = (u8)logbuf[i];
	h = fnv1a((const unsigned char *)logbuf, loglen);
	memcpy(trailer, "[M30UBOOTLOG fnv=", 17);
	for (i = 0; i < 8; i++)
		trailer[17 + i] = hexd[(h >> (28 - 4 * i)) & 15];
	trailer[25] = ']';
	trailer[26] = '\n';
	trailer[27] = 0;
	for (i = 0; i < 27; i++) data[loglen + i] = (u8)trailer[i];
	hdr[2] = (u32)total;
	hdr2[0] = 0x43474244U;
	hdr2[1] = 0;
	for (i = 0; i < loglen; i++) data2[i] = (u8)logbuf[i];
	for (i = 0; i < 27; i++) data2[loglen + i] = (u8)trailer[i];
	hdr2[2] = (u32)total;
	/* Write the record back to DRAM: a dirty line would be lost when the
	 * phone is forced off, and the log is the only evidence channel. */
	for (i = 0; i < total; i += 64) {
		__asm__ volatile("dc cvac, %0" :: "r"(slot_v + i) : "memory");
		__asm__ volatile("dc cvac, %0" :: "r"(slot_v - 0x4000UL + i) : "memory");
	}
	__asm__ volatile("dsb sy" ::: "memory");
}

/* Append one marker (8-byte tag + 64-bit value) to the live pmsg record
 * at both zone offsets, then write the lines back to DRAM. Used by the
 * boot core to publish XNU's loader_checkpoint crumbs after handoff. */
static void pmsg_append(u32 tag0, u32 tag1, u64 value)
{
	unsigned long slot_v = PSTORE_SLOT_PA;
	__asm__ volatile("" : "+r"(slot_v));
	volatile u32 *hdr = (volatile u32 *)(uintptr_t)slot_v;
	u32 size = hdr[2];
	volatile u32 *p, *h2, *p2;

	if (size < 12U || size > PSTORE_SLOT_SIZE - 16U)
		return;
	p = (volatile u32 *)(uintptr_t)(slot_v + size);
	p[0] = tag0;
	p[1] = tag1;
	p[2] = (u32)value;
	p[3] = (u32)(value >> 32);
	hdr[2] = size + 16U;
	h2 = (volatile u32 *)(uintptr_t)(slot_v - 0x4000UL);
	p2 = (volatile u32 *)(uintptr_t)(slot_v - 0x4000UL + size);
	p2[0] = tag0;
	p2[1] = tag1;
	p2[2] = (u32)value;
	p2[3] = (u32)(value >> 32);
	h2[2] = size + 16U;
	__asm__ volatile("dc cvac, %0" :: "r"(p) : "memory");
	__asm__ volatile("dc cvac, %0" :: "r"(hdr) : "memory");
	__asm__ volatile("dc cvac, %0" :: "r"(p2) : "memory");
	__asm__ volatile("dc cvac, %0" :: "r"(h2) : "memory");
	__asm__ volatile("dsb sy" ::: "memory");
}

/* --- framebuffer stage bands (visible progress trace) ------------------
 * DECON is in manual-trigger mode: fb writes are invisible until the
 * 0x14860070 trigger (0x1281) is written + dsb. Each shim stage paints one
 * 150-row band at a distinct y offset with a distinct word, then kicks.
 * Bands (y in framebuffer rows, 4320-byte stride):
 *   170 red, 340 green, 510 blue, 680 yellow, 850 cyan
 *   1020 boot-core cluster: green=big/A73 direct, orange=small/A53->PSCI
 *   1190 handoff: white=PSCI CPU_ON sent, gold=A73 alive/jumping
 *   1360/1530/1700/2040/2210  observer only (SHIM_OBSERVER; off on device)
 *   1870 loader_live magic present (green) / absent (magenta)
 * The kernel itself continues the trace at y=2020 (20 free rows between the
 * 1870 and 2040 bands): its LOADER_CHECKPOINT macro paints one white block
 * per start.s checkpoint reached while the MMU is still off, so the last
 * block shows how far XNU got. The asm fill in entry.S covers y=0..7. */
static unsigned long hw_fb_ready;
static void fb_band(unsigned y, u32 word)
{
	/* Bands are off: the screen carries the live text trail instead. */
	(void)y; (void)word;
	return;
	if (!hw_fb_ready) return;
	volatile u32 *fb = (volatile u32 *)(uintptr_t)hw_fb_ready;
	u32 *row = (u32 *)((unsigned char *)fb + (unsigned long)y * 4320UL);
	for (unsigned r = 0; r < 150; r++) {
		u32 *rw = row + r * (4320U / 4U);
		for (unsigned i = 0; i < 4320U / 4U; i++) rw[i] = word;
	}
	__asm__ volatile("dsb sy" ::: "memory");
	if (SHIM_DECON_BASE)
		*(volatile u32 *)(uintptr_t)SHIM_DECON_BASE = 0x1281U;
	__asm__ volatile("dsb sy" ::: "memory");
}
/* --- M20-donor text console (shim/m20lte/fbtext.c) -------------------
 * State as readable text at the top of the framebuffer, additive to the
 * bands. Same 5x7 font, scale and placement as the proven M20 donor; both
 * framebuffer halves are painted. */
#define TEXT_TOP 200U
#define TEXT_SCALE 5U
#define TEXT_CELL_W (6U * TEXT_SCALE)
#define TEXT_CELL_H (10U * TEXT_SCALE)
struct glyph { char ch; u8 rows[7]; };
static const struct glyph text_font[] = {
	{' ',{0,0,0,0,0,0,0}}, {'-',{0,0,0,31,0,0,0}}, {':',{0,4,4,0,4,4,0}},
	{'?',{14,17,1,2,4,0,4}}, {'.',{0,0,0,0,0,12,12}}, {'=',{0,0,31,0,31,0,0}},
	{'0',{14,17,19,21,25,17,14}}, {'1',{4,12,4,4,4,4,14}},
	{'2',{14,17,1,2,4,8,31}}, {'3',{30,1,1,14,1,1,30}},
	{'4',{2,6,10,18,31,2,2}}, {'5',{31,16,30,1,1,17,14}},
	{'6',{6,8,16,30,17,17,14}}, {'7',{31,1,2,4,8,8,8}},
	{'8',{14,17,17,14,17,17,14}}, {'9',{14,17,17,15,1,2,12}},
	{'A',{14,17,17,31,17,17,17}}, {'B',{30,17,17,30,17,17,30}},
	{'C',{14,17,16,16,16,17,14}}, {'D',{30,17,17,17,17,17,30}},
	{'E',{31,16,16,30,16,16,31}}, {'F',{31,16,16,30,16,16,16}},
	{'G',{14,17,16,23,17,17,14}}, {'H',{17,17,17,31,17,17,17}},
	{'I',{14,4,4,4,4,4,14}}, {'J',{7,2,2,2,18,18,12}},
	{'K',{17,18,20,24,20,18,17}}, {'L',{16,16,16,16,16,16,31}},
	{'M',{17,27,21,21,17,17,17}}, {'N',{17,25,21,19,17,17,17}},
	{'O',{14,17,17,17,17,17,14}}, {'P',{30,17,17,30,16,16,16}},
	{'Q',{14,17,17,17,21,18,13}}, {'R',{30,17,17,30,20,18,17}},
	{'S',{15,16,16,14,1,1,30}}, {'T',{31,4,4,4,4,4,4}},
	{'U',{17,17,17,17,17,17,14}}, {'V',{17,17,17,17,17,10,4}},
	{'W',{17,17,17,21,21,21,10}}, {'X',{17,17,10,4,10,17,17}},
	{'Y',{17,17,10,4,4,4,4}}, {'Z',{31,1,2,4,8,16,31}},
};
static const u8 *text_glyph(char ch)
{
	if (ch >= 'a' && ch <= 'z') ch -= 'a' - 'A';
	for (unsigned i = 0; i < sizeof(text_font) / sizeof(text_font[0]); ++i)
		if (text_font[i].ch == ch) return text_font[i].rows;
	return text_font[3].rows;
}
static void fb_text(unsigned row, const char *s)
{
	unsigned top = TEXT_TOP + row * TEXT_CELL_H;
	volatile u32 *fb;
	if (!hw_fb_ready) return;
	fb = (volatile u32 *)(uintptr_t)hw_fb_ready;
	if (top + 7U * TEXT_SCALE >= 2340U) return;
	/* No background fill: the glyphs are drawn over the existing bands so
	 * every band keeps its position, color and meaning. */
	for (unsigned col = 0; s[col] && 36U + (col + 1U) * TEXT_CELL_W <= 1080U; ++col) {
		const u8 *g = text_glyph(s[col]);
		for (unsigned gy = 0; gy < 7; ++gy)
			for (unsigned gx = 0; gx < 5; ++gx) {
				if (!(g[gy] & (1U << (4 - gx)))) continue;
				for (unsigned sy = 0; sy < TEXT_SCALE; ++sy)
					for (unsigned sx = 0; sx < TEXT_SCALE; ++sx) {
						unsigned x = 36U + col * TEXT_CELL_W + gx * TEXT_SCALE + sx;
						unsigned y = top + gy * TEXT_SCALE + sy;
						fb[(unsigned long)y * 1080U + x] = 0xFFFFFFFFU;
						fb[(unsigned long)(y + 2340U) * 1080U + x] = 0xFFFFFFFFU;
					}
			}
	}
	__asm__ volatile("dsb sy" ::: "memory");
	if (SHIM_DECON_BASE)
		*(volatile u32 *)(uintptr_t)SHIM_DECON_BASE = 0x1281U;
	__asm__ volatile("dsb sy" ::: "memory");
}
static void fb_text_hex(unsigned row, const char *label, u64 value)
{
	char line[40];
	unsigned n = 0;
	static const char hexd[] = "0123456789abcdef";
	while (label[n] && n < 20) { line[n] = label[n]; ++n; }
	line[n++] = ' ';
	for (int shift = 60; shift >= 0; shift -= 4)
		line[n++] = hexd[(unsigned)(value >> shift) & 15U];
	line[n] = 0;
	fb_text(row, line);
}

/* --- FDT walker --------------------------------------------------------- */
static u32 rd32be(const unsigned char *p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }

struct hw_info {
	u64 bank_base, bank_size;
	u64 initrd_start, initrd_end;
	int addr_cells, size_cells;
	unsigned char kaslr_seed[256];
	unsigned kaslr_len;
	unsigned ncores;
	u32 core_mpidr[16];
	u32 core_small[16];
	u64 core_clock[16];
	u64 gic_reg[8]; /* addr,size pairs, up to 4 regions */
	unsigned gic_regions;
	char gic_compat[48];
	int uart_present;
	u64 uart_clockfreq;
	u64 fb_base, fb_size;
};

static u64 cells_value(const unsigned char *v, u32 len, unsigned ncells, unsigned skip)
{
	u64 out = 0;
	unsigned i;
	for (i = 0; i < ncells; i++) {
		unsigned off = 4 * (skip + i);
		if (off + 4 > len) break;
		out = (out << 32) | rd32be(v + off);
	}
	return out;
}

static int fdt_collect(const unsigned char *fdt, struct hw_info *hw)
{
	u32 off_struct, off_strings, size_struct;
	const unsigned char *strings;
	const unsigned char *p, *end;
	char names[16][40];
	unsigned sp = 0;
	int cur_cpu = -1;

	memset(hw, 0, sizeof(*hw));
	hw->addr_cells = 2;
	hw->size_cells = 1;
	if (!fdt || rd32be(fdt) != 0xd00dfeed)
		return -1;
	off_struct = rd32be(fdt + 8);
	off_strings = rd32be(fdt + 12);
	size_struct = rd32be(fdt + 36);
	strings = fdt + off_strings;
	p = fdt + off_struct;
	end = p + size_struct;

	while (p < end) {
		u32 tok = rd32be(p); p += 4;
		if (tok == 9) break;
		if (tok == 4) continue;
		if (tok == 1) {
			unsigned nlen = 0;
			while (p[nlen]) nlen++;
			if (sp >= 16) return -1;
			memset(names[sp], 0, 40);
			memcpy(names[sp], p, nlen < 39 ? nlen : 39);
			p += (nlen + 4) & ~3u;
			sp++;
			/* classify cpu nodes: parent named "cpus" */
			cur_cpu = -1;
			if (sp >= 2 && streq(names[sp - 2], "cpus") && hw->ncores < 16) {
				cur_cpu = (int)hw->ncores;
				hw->ncores++;
			}
			continue;
		}
		if (tok == 2) { if (sp) sp--; cur_cpu = -1; continue; }
		if (tok != 3) return -1;
		{
			u32 len = rd32be(p), nameoff = rd32be(p + 4);
			const unsigned char *val = p + 8;
			const char *pname = (const char *)(strings + nameoff);
			const char *node = sp ? names[sp - 1] : "";
			unsigned depth = sp;
			int is_root = (depth == 1);
			int is_memory = contains(node, "memory@");
			int is_chosen = streq(node, "chosen");
			int is_timer = streq(node, "timer");
			int is_gic = contains(node, "interrupt-controller");
			int is_uart = contains(node, "serial@13820000");
			int is_fb = contains(node, "framebuffer@");

			if (is_root && streq(pname, "#address-cells") && len >= 4)
				hw->addr_cells = (int)rd32be(val);
			if (is_root && streq(pname, "#size-cells") && len >= 4)
				hw->size_cells = (int)rd32be(val);
			if (is_memory && streq(pname, "reg") && hw->bank_base == 0 && len >= 8) {
				u64 base = cells_value(val, len, (unsigned)hw->addr_cells, 0);
				u64 size = cells_value(val, len, (unsigned)hw->size_cells, (unsigned)hw->addr_cells);
				if (base < 0x100000000ULL) {
					hw->bank_base = base;
					hw->bank_size = size;
				}
			}
			if (is_chosen && streq(pname, "linux,initrd-start"))
				hw->initrd_start = cells_value(val, len, (unsigned)hw->addr_cells, 0);
			if (is_chosen && streq(pname, "linux,initrd-end"))
				hw->initrd_end = cells_value(val, len, (unsigned)hw->addr_cells, 0);
			if (is_chosen && streq(pname, "kaslr-seed")) {
				unsigned copy = len < 256 ? len : 256;
				memcpy(hw->kaslr_seed, val, copy);
				hw->kaslr_len = copy;
			}
			if (cur_cpu >= 0) {
				/* CPU "reg" is 1 or 2 cells; the MPIDR is the low
				 * (last) cell.  The stock M30 DTB uses 2 cells
				 * (<0x0 MPIDR>), so reading the first cell would
				 * make every core's id 0. */
				if (streq(pname, "reg") && len >= 4)
					hw->core_mpidr[cur_cpu] = rd32be(val + ((len >= 8) ? len - 4 : 0));
				if (streq(pname, "compatible") && len >= 12 && contains((const char *)val, "cortex-a53"))
					hw->core_small[cur_cpu] = 1;
				if (streq(pname, "clock-frequency") && len >= 4)
					hw->core_clock[cur_cpu] = rd32be(val);
			}
			if (is_timer && streq(pname, "clock-frequency") && len >= 4)
				hw->uart_clockfreq = rd32be(val);
			if (is_gic && streq(pname, "reg")) {
				unsigned stride = (unsigned)(hw->addr_cells + hw->size_cells);
				unsigned i;
				for (i = 0; i < 4 && (i + 1) * stride * 4 <= len; i++) {
					hw->gic_reg[2 * i] = cells_value(val, len, (unsigned)hw->addr_cells, i * stride);
					hw->gic_reg[2 * i + 1] = cells_value(val, len, (unsigned)hw->size_cells, i * stride + (unsigned)hw->addr_cells);
					hw->gic_regions = i + 1;
				}
			}
			if (is_gic && streq(pname, "compatible") && len > 1) {
				unsigned copy = len - 1 < 47 ? len - 1 : 47;
				memcpy(hw->gic_compat, val, copy);
				hw->gic_compat[copy] = 0;
			}
			if (is_uart && streq(pname, "reg"))
				hw->uart_present = 1;
			if (is_fb && streq(pname, "reg") && len >= 8) {
				hw->fb_base = cells_value(val, len, (unsigned)hw->addr_cells, 0);
				hw->fb_size = cells_value(val, len, (unsigned)hw->size_cells, (unsigned)hw->addr_cells);
			}
			p = val + ((len + 3) & ~3u);
		}
	}
	return hw->bank_base ? 0 : -1;
}

/* v68-style fallback (commit 18322e15 devices/m30lte.c, from the live
 * Android DT): values used only if x0 carries no usable DTB, so the
 * loader never depends on S-Boot DTB handoff correctness. */
static void fallback_hw(struct hw_info *hw)
{
	unsigned i;
	memset(hw, 0, sizeof(*hw));
	hw->addr_cells = 2;
	hw->size_cells = 1;
	hw->bank_base = 0x80000000ULL;
	hw->bank_size = 0x3da00000ULL;
	/* Stock M30 (Exynos 7904) DTB order: six Cortex-A53 whose MPIDR is
	 * 0x1xx/0x2xx (cluster in Aff1), then two Cortex-A73 at 0x0/0x1. */
	hw->ncores = 8;
	hw->core_mpidr[0] = 0x100; hw->core_mpidr[1] = 0x101;
	hw->core_mpidr[2] = 0x102; hw->core_mpidr[3] = 0x103;
	hw->core_mpidr[4] = 0x200; hw->core_mpidr[5] = 0x201;
	for (i = 0; i < 6; i++) hw->core_small[i] = 1;
	hw->core_mpidr[6] = 0x0; hw->core_mpidr[7] = 0x1;
	hw->gic_regions = 2;
	hw->gic_reg[0] = 0x12301000ULL; hw->gic_reg[1] = 0x10000ULL;
	hw->gic_reg[2] = 0x12302000ULL; hw->gic_reg[3] = 0x100000ULL;
	memcpy(hw->gic_compat, "arm,gic-v3", 10);
	hw->uart_present = 1;
	hw->uart_clockfreq = 26000000ULL;
	hw->fb_base = SHIM_FB_BASE;   /* live-DT framebuffer@0xec000000 */
	hw->fb_size = 0x01400000ULL;
}

/*
 * The M30's Cortex-A53/A73 split is encoded in MPIDR Aff1, not Aff2:
 * A73 = 0x0/0x1 (Aff1 == 0), A53 = 0x1xx/0x2xx.  Aff2 is zero for every
 * core, so testing it (as this loader used to) always claims "already on
 * an A73" even when S-Boot started us on an A53, and an A53 cannot run
 * the 16K-page kernel.  Prefer the DTB's per-core "compatible" (core_small),
 * and fall back to the Aff1 rule only when the boot core is not listed.
 * XNU itself derives cluster ids from Aff1 (MPIDR_CLUSTER_ID), so this
 * matches what the kernel will see.
 */
static int core_is_small(const struct hw_info *hw, u64 mpidr)
{
	unsigned i;
	u32 m = (u32)(mpidr & 0xFFFFFFULL);

	for (i = 0; i < hw->ncores; i++)
		if (hw->core_mpidr[i] == m)
			return hw->core_small[i] ? 1 : 0;
	return ((mpidr >> 8) & 0xFF) != 0;
}

static u64 pick_big_core(const struct hw_info *hw)
{
	unsigned i;

	for (i = 0; i < hw->ncores; i++)
		if (!hw->core_small[i])
			return hw->core_mpidr[i];
	return 0;
}

/* --- boot_args / Mach-O (formats from the HakiOS loader sources) ------ */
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
#define PAGE_16K 0x4000ULL
#define PANIC_RESERVE 0x100000ULL

static int fail(const char *msg)
{
	log_line(msg);
	fb_text(5, "LOADER FAIL");
	fb_text(6, msg);
	fb_band(1360, 0xFFFF0000U); /* FAIL marker (observer-only slot; off on device) */
	pstore_flush();
	/* M20-proven Exynos7904 PMU recovery request (0x11c80000: INFORM2,
	 * INFORM3=recovery, SWRESET). No partition is written; the phone
	 * returns to TWRP so the pmsg log above can be read back. */
#if SHIM_PMU
	wr32_at(PMU_BASE_ADDR + 0x808, 0x12345678U);
	wr32_at(PMU_BASE_ADDR + 0x80c, 0x12345674U);
	__asm__ volatile("dsb sy" ::: "memory");
	wr32_at(PMU_BASE_ADDR + 0x400, 1U);
	__asm__ volatile("dsb sy" ::: "memory");
#endif
	for (;;) { __asm__ volatile("wfe"); }
	return -1;
}

/* --- ADT writer --------------------------------------------------------- */
struct adt_writer { unsigned char *base, *cur, *end; u32 *counts[16]; int depth; int overflow; };
static u32 adt_spare[2];
static int adt_room(struct adt_writer *w, unsigned long n)
{
	if (!w->overflow && w->end && (u64)(w->end - w->cur) < n) w->overflow = 1;
	return !w->overflow;
}
static __attribute__((noinline)) void adt_prop(struct adt_writer *w, const char *name, const void *data, u32 len)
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
static __attribute__((noinline)) void adt_prop_str(struct adt_writer *w, const char *name, const char *v)
{ adt_prop(w, name, v, (u32)strlen_(v) + 1); }
static void adt_prop_u32(struct adt_writer *w, const char *name, u32 v)
{ adt_prop(w, name, &v, sizeof(v)); }
static void adt_prop_u64(struct adt_writer *w, const char *name, u64 v)
{ adt_prop(w, name, &v, sizeof(v)); }
static __attribute__((noinline)) void adt_begin(struct adt_writer *w, const char *name)
{
	if (w->depth > 0) w->counts[w->depth - 1][1]++;
	if (!adt_room(w, 8)) { w->counts[w->depth++] = adt_spare; return; }
	w->counts[w->depth++] = (u32 *)w->cur;
	memset(w->cur, 0, 8);
	w->cur += 8;
	adt_prop_str(w, "name", name);
}
static __attribute__((noinline)) void adt_end(struct adt_writer *w) { w->depth--; }

/* Minimal empty CHRP NVRAM image (format per the loader's nvram.c spec). */
static void nvram_chrp_header(unsigned char *h, unsigned char sig, unsigned bytes, const char *name)
{
	unsigned blocks = bytes / 16, sum, i;
	memset(h, 0, 16);
	h[0] = sig;
	h[2] = (unsigned char)blocks;
	h[3] = (unsigned char)(blocks >> 8);
	memcpy(h + 4, name, strlen_(name));
	sum = h[0];
	for (i = 2; i < 16; i++) sum += h[i];
	while (sum > 0xff) sum = (sum & 0xff) + (sum >> 8);
	h[1] = (unsigned char)sum;
}
static void build_nvram_image(unsigned char *image)
{
	u32 lo = 1, hi = 0, generation = 1, adler, i;
	memset(image, 0, 0x2000);
	nvram_chrp_header(image, 0x5a, 0x20, "nvram");
	nvram_chrp_header(image + 0x20, 0x70, 0x2000 - 0x20, "common");
	memcpy(image + 20, &generation, 4);
	for (i = 20; i < 0x2000; i++) {
		lo = (lo + image[i]) % 65521;
		hi = (hi + lo) % 65521;
	}
	adler = (hi << 16) | lo;
	memcpy(image + 16, &adler, 4);
}

/* Locate loader_live without symbols: its first word is "XNULIVE!"
 * (and magic2/magic3/magic4 follow at +80/+104/+120). Scans the loaded
 * segments of the Mach-O image and returns the struct's physical
 * address, or 0. Needed when the kernelcache has no LC_SYMTAB. */
static u64 find_loader_live_pa(const unsigned char *kernel, unsigned long kernel_size,
			       u64 slide)
{
	const struct mach_header_64 *mh = (const struct mach_header_64 *)kernel;
	u64 at = sizeof(*mh);
	u32 i;
	if (kernel_size < sizeof(*mh) || mh->magic != 0xFEEDFACFu)
		return 0;
	for (i = 0; i < mh->ncmds; i++) {
		const unsigned char *lc = kernel + at;
		u32 cmd = *(const u32 *)lc, cmdsize = *(const u32 *)(lc + 4);
		if (cmd == 0x19 && cmdsize >= sizeof(struct segment_command_64)) {
			const struct segment_command_64 *sg = (const struct segment_command_64 *)lc;
			u64 off;
			if (sg->fileoff <= kernel_size &&
			    sg->filesize <= kernel_size - sg->fileoff) {
				for (off = 0; off + 128 <= sg->filesize; off += 8) {
					const u64 *w = (const u64 *)(kernel + sg->fileoff + off);
					if (w[0] == 0x214556494c554e58ULL &&
					    w[10] == 0x324556494c554e58ULL &&
					    w[13] == 0x334556494c554e58ULL &&
					    w[15] == 0x344556494c554e58ULL)
						return sg->vmaddr + slide + off;
				}
			}
		}
		if (cmdsize < 8)
			break;
		at += cmdsize;
	}
	return 0;
}

/* Resolve a Mach-O symbol's physical address from LC_SYMTAB.
 * Returns va+slide, or 0 if not found. Proven input: the CI-built
 * kernelcache symtab carries _loader_live (VA 0xfffffff007c55360,
 * PA 0x83c55360 with slide 0x107c000000). */
static u64 find_kernel_symbol_pa(const unsigned char *kernel, unsigned long kernel_size,
				 const char *name, u64 slide)
{
	const struct mach_header_64 *mh = (const struct mach_header_64 *)kernel;
	u64 at = sizeof(*mh);
	u32 i;
	if (kernel_size < sizeof(*mh) || mh->magic != 0xFEEDFACFu)
		return 0;
	for (i = 0; i < mh->ncmds; i++) {
		const unsigned char *lc = kernel + at;
		u32 cmd = *(const u32 *)lc, cmdsize = *(const u32 *)(lc + 4);
		if (cmd == 0x2 && cmdsize >= 24) { /* LC_SYMTAB */
			u32 symoff = *(const u32 *)(lc + 8), nsyms = *(const u32 *)(lc + 12);
			u32 stroff = *(const u32 *)(lc + 16);
			u32 sidx;
			for (sidx = 0; sidx < nsyms; sidx++) {
				const unsigned char *nl = kernel + symoff + (u64)sidx * 16;
				u32 strx = *(const u32 *)nl;
				u64 val = *(const u64 *)(nl + 8);
				if (!val || strx == 0)
					continue;
				if (streq((const char *)(kernel + stroff + strx), name))
					return val + slide;
			}
			return 0;
		}
		if (cmdsize < 8)
			break;
		at += cmdsize;
	}
	return 0;
}

/* Observer core main: poll loader_live heartbeat/crumb (read-only),
 * paint one 24-row band per new crumb value at y=120+min(crumb,60)*24,
 * a band at y=108 on first heartbeat, timeout band y=1700 after ~120 s.
 * Exits via CPU_OFF so XNU can start this core itself later. Never
 * writes kernel memory. Runs with MMU off on an A53 core. */
void observer_main(u64 live_pa);
void observer_main(u64 live_pa)
{
	if (*(volatile u64 *)(uintptr_t)live_pa != 0x214556494c554e58ULL)
		fb_band(1870, 0xFFFF00FFU); /* loader_live magic absent: PA wrong */
	volatile u64 *heartbeat = (volatile u64 *)(uintptr_t)(live_pa + 8);
	volatile u64 *crumb = (volatile u64 *)(uintptr_t)(live_pa + 96);
	u64 last_crumb = 0xffffffffffffffffULL, last_hb = 0;
	int waited_ms = 0;
	if (!live_pa)
		for (;;) { __asm__ volatile("wfe"); }
	for (;;) {
		u64 c = *crumb, h = *heartbeat;
		if (c != last_crumb && c != 0xffffffffffffffffULL) {
			fb_band(2040, 0xFFFFFFFFU);
			last_crumb = c;
		}
		if (h != last_hb) {
			if (last_hb == 0 && h != 0)
				fb_band(2040, 0xFF8080FFU);
			last_hb = h;
		}
		if ((c >= 64 && h != 0) || waited_ms >= 120000) {
			if (waited_ms >= 120000)
				fb_band(2210, 0xFFFF8000U);
			break;
		}
		delay_ms(10);
		waited_ms += 10;
	}
	(void)smc_call(PSCI_CPU_OFF_fn, 0, 0, 0);
	for (;;) { __asm__ volatile("wfe"); }
}

void shim_main(const void *dtb_ptr);
void shim_main(const void *dtb_ptr)
{
	struct hw_info hw;
	const unsigned char *ramdisk;
	unsigned long ramdisk_size;
	const unsigned char *xnup;
	const unsigned char *kernel = 0, *kramdisk = 0, *adt_blob = 0;
	unsigned long kernel_size = 0, kramdisk_size = 0, adt_size = 0;
	const char *payload_cmdline = "";
	unsigned long payload_memsize = 0;
	u64 phys_base, slide, win_size, kern_hi, top, ba_pa, entry_pa = 0;
	u64 boot_mpidr;
	u64 vm_lo = ~0ULL, vm_hi = 0;
	static char shim_cmdline[1024];

	/* First reliable marker is the asm M30ENTRY store + this ramoops
	 * flush; UART init/polling may only follow, never precede, it. */
	log_line("[shim] entry");
	{
		u64 el, sctlr, sp;
		__asm__ volatile("mrs %0, currentel" : "=r"(el));
		log_hex("[shim] currentel=", el);
		log_hex("[shim] dtb=", (u64)(uintptr_t)dtb_ptr);
		__asm__ volatile("mrs %0, sctlr_el1" : "=r"(sctlr));
		log_hex("[shim] sctlr=", sctlr);
		__asm__ volatile("mov %0, sp" : "=r"(sp));
		log_hex("[shim] sp=", sp);
	}
	pstore_flush();
	uart_init();
	log_line("[shim] uart init done");
	pstore_flush();
	if (fdt_collect(dtb_ptr, &hw) != 0) {
		log_line("[shim] no usable DTB in x0, using v68 fallback hw");
		pstore_flush();
		fallback_hw(&hw);
	}
	hw_fb_ready = hw.fb_base ? hw.fb_base : SHIM_FB_BASE;
	fb_text(0, "M30LTE XNU LOADER");
	fb_band(170, 0xFFFF0000U);
	log_line("[shim] dtb collected");
	fb_band(340, 0xFF00FF00U);

	/* Which core will actually execute XNU?  If S-Boot put us on a small
	 * (A53) core, hand off to the first big (A73) core; otherwise stay. */
	{
		u64 cur;
		__asm__ volatile("mrs %0, mpidr_el1" : "=r"(cur));
		boot_mpidr = core_is_small(&hw, cur) ? pick_big_core(&hw)
						     : (cur & 0xFFFFFFULL);
	}

	/* Primary discovery (v68-style): XNUP appended inside the kernel
	 * slot at PAYLOAD_SLOT_OFFSET past the load base, found by scanning
	 * from the PC-relative load base (_start is at offset 0). No DTB
	 * initrd properties or fixed ramdisk address are assumed. */
	xnup = 0;
	{
		uintptr_t base = 0, addr;
		__asm__ volatile("adr %0, _start" : "=r"(base));
		for (addr = base + PAYLOAD_SLOT_OFFSET; addr < base + 0x2000000UL; addr += 16) {
			const u32 *hdr = (const u32 *)(uintptr_t)addr;
			u32 total;
			if (hdr[0] != 0x50554E58u) continue;
			total = hdr[1];
			if (total < 24 || total > 0x2000000UL) continue;
			xnup = (const unsigned char *)(uintptr_t)addr;
			break;
		}
	}
	if (!xnup) {
		/* Fallback only: HKUB ramdisk via DTB initrd props / fixed addr. */
		if (hw.initrd_start && hw.initrd_end > hw.initrd_start) {
			ramdisk = (const unsigned char *)(uintptr_t)hw.initrd_start;
			ramdisk_size = (unsigned long)(hw.initrd_end - hw.initrd_start);
		} else {
			ramdisk = (const unsigned char *)(uintptr_t)0x11000000UL;
			ramdisk_size = 0x4000000UL;
		}
		if (memcmp(ramdisk, "HKUB", 4) == 0) {
			u32 hkub_count = *(const u32 *)(ramdisk + 8);
			u32 i;
			for (i = 0; i < hkub_count && i < 16; i++) {
				const unsigned char *e = ramdisk + 16 + 32 * i;
				u32 off = *(const u32 *)(e + 16);
				u32 sz = *(const u32 *)(e + 20);
				if (memcmp(e, "payload", 7) == 0 && (u64)off + sz <= ramdisk_size) {
					xnup = ramdisk + off;
					break;
				}
			}
		}
	}
	if (!xnup) {
		fail("[shim] FAIL: no XNUP payload in kernel slot or HKUB");
		return;
	}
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
	fb_band(510, 0xFF0000FFU);
	log_line("[shim] payload parsed");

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
			if (cmd == 0x19) {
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
			} else if (cmd == 0x5) {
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

	phys_base = hw.bank_base & ~0x1FFFFFFULL;
	win_size = hw.bank_base + hw.bank_size - phys_base;
	slide = phys_base - KERNEL_VIRT_BASE;
	g_live_pa = find_kernel_symbol_pa(kernel, kernel_size, "_loader_live", slide);
	if (!g_live_pa)
		g_live_pa = find_loader_live_pa(kernel, kernel_size, slide);
	log_hex("[shim] live_pa=", g_live_pa);
	{
		/* The ring goes in loader_log's unused tail (max log_len is 0x140000 of
		 * 0x180000), so the kernel writes it through a VA it already owns. */
		u64 lp = find_kernel_symbol_pa(kernel, kernel_size, "_loader_log", slide);
		if (lp) {
			g_trace_va = (lp - slide) + 0x17F000ULL;
		} else if (g_live_pa) {
			/* no symtab entry: take the log VA from loader_live itself */
			volatile u64 *lvp = (volatile u64 *)(uintptr_t)(g_live_pa + 16);
			__asm__ volatile("dc civac, %0" :: "r"(lvp) : "memory");
			__asm__ volatile("dsb sy" ::: "memory");
			if (*lvp >= KERNEL_VIRT_BASE && *lvp < KERNEL_VIRT_BASE + win_size)
				g_trace_va = *lvp + 0x17F000ULL;
		}
	}
	log_hex("[shim] trace_va=", g_trace_va);
	{
		u64 rd_pa, rd_size, dt_pa, ba_pa2;
		const struct mach_header_64 *mh = (const struct mach_header_64 *)kernel;
		u64 at = sizeof(*mh);
		u32 i;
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
		/* Loader-side PA verification AFTER segment copy (same core): */
		if (g_live_pa) {
			u64 mg = *(volatile u64 *)(uintptr_t)g_live_pa;
			fb_band(1870, mg == 0x214556494c554e58ULL ? 0xFF00FF00U : 0xFFFF00FFU);
		}
		/* Install XNU early-exception return stub (loader_stub_slot):
		 * slot[1]=stub PA in panic reserve, slot[3]=slide. The kernel's
		 * early vector jumps there (MMU off) on any pre-common_start fault. */
		{
			u64 slot_pa = find_kernel_symbol_pa(kernel, kernel_size, "_loader_stub_slot", slide);
			if (slot_pa && *(volatile u64 *)(uintptr_t)slot_pa == 0x545352444C554E58ULL) {
				u64 reserve = phys_base + win_size - 0x100000ULL;
				u64 stub_pa = reserve + 0x80000ULL;
				unsigned long stub_len = (unsigned long)(__return_stub_end - __return_stub_start);
				unsigned long base = (unsigned long)(uintptr_t)__return_stub_start;
				memcpy((void *)(uintptr_t)stub_pa, __return_stub_start, stub_len);
				*(volatile u64 *)(uintptr_t)(stub_pa + ((unsigned long)(uintptr_t)stub_stack_top - base)) = stub_pa + 0x8000ULL;
				*(volatile u64 *)(uintptr_t)(stub_pa + ((unsigned long)(uintptr_t)stub_text_lo - base)) = vm_lo + slide;
				*(volatile u64 *)(uintptr_t)(stub_pa + ((unsigned long)(uintptr_t)stub_text_hi - base)) = vm_hi + slide;
				*(volatile u64 *)(uintptr_t)(stub_pa + ((unsigned long)(uintptr_t)stub_fb_base - base)) = SHIM_FB_BASE;
				*(volatile u64 *)(uintptr_t)(stub_pa + ((unsigned long)(uintptr_t)stub_pstore - base)) = PSTORE_SLOT_PA;
				*(volatile u64 *)(uintptr_t)(slot_pa + 8) = stub_pa;
				*(volatile u64 *)(uintptr_t)(slot_pa + 16) = 0;
				*(volatile u64 *)(uintptr_t)(slot_pa + 24) = slide;
				/* Enable the kernel's own passive progress bar (start.s
				 * LOADER_CHECKPOINT): it paints one white block per
				 * checkpoint passed in the free 20-row strip at y=2020,
				 * while the MMU is still off. 0 would disable it. */
				*(volatile u64 *)(uintptr_t)(slot_pa + 32) = hw_fb_ready;
				*(volatile u64 *)(uintptr_t)(slot_pa + 40) = 4320;
				*(volatile u64 *)(uintptr_t)(slot_pa + 72) = SHIM_DECON_BASE;
				/* Trace ring disabled: the assumed loader_log tail holds other
				 * live kernel data (see the 2026-12-16 memory dump), so writing
				 * there is unsafe until an explicit pmap mapping exists. */
				*(volatile u64 *)(uintptr_t)(slot_pa + 80) = 0;
				__asm__ volatile("dsb sy" ::: "memory");
			}
		}
		log_line("[shim] kernel+ramdisk loaded");

		{
			unsigned n = 0;
			const char *c;
			for (c = "debug=0x8 serial=3 cpus=1 "; *c && n < 1023; c++)
				shim_cmdline[n++] = *c;
			for (c = payload_cmdline; *c && n < 1023; c++)
				shim_cmdline[n++] = *c;
			shim_cmdline[n] = 0;
		}

		{
			u64 dt_len;
			if (adt_blob && adt_size) {
				memcpy((void *)(uintptr_t)dt_pa, adt_blob, adt_size);
				dt_len = adt_size;
			} else {
				struct adt_writer w;
				static unsigned char nvram_image[0x2000];
				static const unsigned char zero_seed[256] = { 0 };
				unsigned ci;
				w.base = w.cur = (unsigned char *)(uintptr_t)dt_pa;
				w.end = w.cur + 0x10000;
				w.depth = 0; w.overflow = 0;
				adt_begin(&w, "device-tree");
				adt_prop_str(&w, "compatible", "m30lte");
				adt_prop_str(&w, "platform-name", "s5e7904");
				adt_prop_u32(&w, "#address-cells", 2);
				adt_prop_u32(&w, "#size-cells", 2);
				adt_begin(&w, "chosen");
				adt_prop_str(&w, "boot-args", shim_cmdline);
				if (hw.kaslr_len)
					adt_prop(&w, "random-seed", hw.kaslr_seed, hw.kaslr_len);
				else
					adt_prop(&w, "random-seed", zero_seed, sizeof(zero_seed));
				adt_prop_u64(&w, "dram-base", phys_base);
				adt_prop_u64(&w, "dram-size", win_size);
				adt_prop_u32(&w, "debug-enabled", 1);
				adt_prop_str(&w, "psci-method", "smc");
				adt_prop_str(&w, "darwin-board", "m30lte");
				adt_prop_u32(&w, "embedded-panic-log-size", 0x80000);
				build_nvram_image(nvram_image);
				adt_prop_u32(&w, "nvram-bank-size", 0x2000);
				adt_prop_u32(&w, "nvram-bank-count", 1);
				adt_prop_u32(&w, "nvram-current-bank", 0);
				adt_prop(&w, "nvram-proxy-data", nvram_image, sizeof(nvram_image));
				adt_begin(&w, "manifest-properties");
				adt_end(&w);
				adt_begin(&w, "memory-map");
				if (kramdisk && kramdisk_size) {
					u64 first[2] = { rd_pa, rd_size };
					adt_prop(&w, "RAMDisk", first, sizeof(first));
				}
				adt_end(&w);
				adt_end(&w);
				adt_begin(&w, "cpus");
				adt_prop_str(&w, "name", "cpus");
				for (ci = 0; ci < hw.ncores; ci++) {
					char cname[8] = { 'c', 'p', 'u', (char)('0' + ci), 0, 0, 0, 0 };
					adt_begin(&w, cname);
					adt_prop_str(&w, "device_type", "cpu");
					adt_prop_str(&w, "state",
					    hw.core_mpidr[ci] == (u32)boot_mpidr ?
					    "running" : "waiting");
					adt_prop_u32(&w, "reg", hw.core_mpidr[ci]);
					adt_prop_u32(&w, "cpu-id", ci);
					{
						/* The timebase is the generic counter's own rate, not the UART's:
						 * XNU's rtclock panics on a 0 Hz timebase. */
						u64 tb;
						__asm__ volatile("mrs %0, cntfrq_el0" : "=r"(tb));
						if (!tb)
							tb = hw.uart_clockfreq ? hw.uart_clockfreq : 24000000ULL;
						adt_prop_u64(&w, "timebase-frequency", tb);
						adt_prop_u64(&w, "fixed-frequency", tb);
					}
					if (hw.core_clock[ci])
						adt_prop_u64(&w, "clock-frequency", hw.core_clock[ci]);
					if (hw.core_small[ci]) {
						adt_prop_u32(&w, "small-core", 1);
						adt_prop_u32(&w, "cluster-type", 'E');
					} else {
						adt_prop_u32(&w, "cluster-type", 'P');
					}
					adt_end(&w);
				}
				adt_end(&w);
				adt_begin(&w, "arm-io");
				adt_prop_str(&w, "device_type", "m30lte");
				{
					u64 ranges[3] = { 0, 0, 0x100000000ULL };
					adt_prop(&w, "ranges", ranges, sizeof(ranges));
				}
				adt_prop_u32(&w, "#address-cells", 2);
				adt_prop_u32(&w, "#size-cells", 2);
				if (hw.gic_regions) {
					adt_begin(&w, "gic");
					adt_prop_str(&w, "device_type", "interrupt-controller");
					adt_prop_str(&w, "compatible", hw.gic_compat[0] ? hw.gic_compat : "arm,gic-v2");
					adt_prop(&w, "reg", hw.gic_reg, hw.gic_regions * 16);
					adt_end(&w);
				}
				if (hw.uart_present) {
					u64 ureg[2] = { UART2_BASE, 0x1000 };
					adt_begin(&w, "uart0");
					adt_prop_str(&w, "device_type", "uart");
					adt_prop_str(&w, "compatible", "samsung,exynos-uart");
					adt_prop(&w, "reg", ureg, sizeof(ureg));
					adt_prop_u32(&w, "boot-console", 1);
					adt_end(&w);
				}
				adt_end(&w);
				adt_end(&w);
				if (w.overflow) {
					fail("[shim] FAIL: ADT overflow");
					return;
				}
				dt_len = (u64)(w.cur - w.base);
			}
			ba_pa = ba_pa2;
			{
				struct boot_args *ba = (struct boot_args *)(uintptr_t)ba_pa;
				unsigned n = 0;
				const char *c;
				/* Boot-path overlap proof: these are the actual physical
				 * ranges. The shim slot is at 0x80080000+PAYLOAD_SLOT_OFFSET
				 * and the 64 KiB stack lives in the shim's .bss, so an
				 * overlap with [ba_pa, ba_pa+sizeof) would show here. */
				log_hex("[shim] dt_pa=", dt_pa);
				log_hex("[shim] ba_pa=", ba_pa);
				log_hex("[shim] hw_addr=", (u64)(uintptr_t)&hw);
				pstore_flush();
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
				/* Video handover (v68-proven fb geometry: panel 1080x2340,
				 * stride 4320, depth 32; base/size from the DT framebuffer
				 * reserved-memory node, v68 fallback values in fallback_hw). */
				if (hw.fb_base && hw.fb_size >= 1080ULL * 2340ULL * 4ULL) {
					ba->video.v_baseAddr = hw.fb_base;
					ba->video.v_display = 1;
					ba->video.v_rowBytes = 1080ULL * 4ULL;
					ba->video.v_width = 1080;
					ba->video.v_height = 2340;
					ba->video.v_depth = 32;
				}
				ba->topOfKernelData = top;
				ba->machineType = 0;
				ba->deviceTreeP = dt_pa - slide;
				ba->deviceTreeLength = (u32)dt_len;
				for (c = shim_cmdline; *c && n < 1023; c++) ba->commandLine[n++] = *c;
				ba->commandLine[n] = 0;
				fb_band(680, 0xFFFFFF00U);
				log_line("[shim] boot_args ready");
				pstore_flush();
				{
					/* M20-proven cache maintenance: S-Boot hands over with
					 * the D-cache on, so clean the lines it may have left
					 * dirty over everything we wrote (kernel segments,
					 * ramdisk, DTB/ADT/boot_args) before XNU enables its
					 * own caches. Then I-cache invalidate + barriers. */
					log_line("[shim] cache clean");
					pstore_flush();
					if (vm_hi > vm_lo) clean_range(vm_lo + slide, vm_hi + slide);
					if (rd_size) clean_range(rd_pa, rd_pa + rd_size);
					clean_range(dt_pa, ba_pa + PAGE_16K);
					log_line("[shim] cache clean done");
					pstore_flush();
					__asm__ volatile("dsb sy\n\tic iallu\n\tdsb sy\n\tisb" ::: "memory");
				}
				{
					u64 entry = entry_pa + slide;
					{
						u64 mpidr, midr;
						__asm__ volatile("mrs %0, mpidr_el1" : "=r"(mpidr));
						__asm__ volatile("mrs %0, midr_el1" : "=r"(midr));
						fb_band(850, 0xFF00FFFFU);
						log_hex("[shim] mpidr=", mpidr);
						log_hex("[shim] midr=", midr);
						fb_text_hex(1, "MPIDR", mpidr);
						fb_text_hex(2, "MIDR", midr);
						pstore_flush();
						/* y=1020 encodes the boot-core cluster from MPIDR Aff1:
						 * big/A73 (Aff1=0) -> 0xFF00FF00 (green word,
						 * direct-branch path below); small/A53
						 * -> 0xFFFF8000 (orange word, PSCI CPU_ON path). */
						fb_band(1020, core_is_small(&hw, mpidr) ? 0xFFFF8000U : 0xFF00FF00U);
						#if SHIM_OBSERVER
						/* Start the A53 observer core (diagnostic only):
						 * polls loader_live crumb/heartbeat after transfer
						 * and paints fb bands. Failure here never blocks
						 * the handoff below. */
						if (g_live_pa)
							fb_band(1360, 0xFF00FFFFU);
						if (g_live_pa) {
							u64 obs_pc;
							observer_alive = 0;
							__asm__ volatile("adr %0, observer_start" : "=r"(obs_pc));
							(void)smc_call(PSCI_CPU_ON_fn, SHIM_OBS_MPIDR, obs_pc, g_live_pa);
							fb_band(1530, 0xFFFF00FFU);
							for (int i = 0; i < 100 && observer_alive != 0xACE1ULL; i++)
								delay_ms(5);
							if (observer_alive != 0xACE1ULL) {
								/* PMU fallback for MPIDR 0x101 (A40 witness form:
								 * cfg-only at PMU+0x2280, no shortstop/seqopt). */
#if SHIM_PMU
								rmw32_at(PMU_BASE_ADDR + 0x2280, 0xF, 0xF);
#endif
								for (int i = 0; i < 400 && observer_alive != 0xACE1ULL; i++)
									delay_ms(5);
							}
							if (observer_alive == 0xACE1ULL)
								fb_band(1700, 0xFF7FFF00U);
							log_line(observer_alive == 0xACE1ULL
								? "[shim] observer core running"
								: "[shim] observer core failed (continuing)");
							pstore_flush();
						}
						#endif
						if (!core_is_small(&hw, mpidr)) {
							/* Already on a big/A73 core: direct jump. */
							fb_band(1190, 0xFFFFD700U);
							__asm__ volatile(
								"msr daifset, #0xf\n"
								"mov x0, %1\n"
								"br %0\n"
								: : "r"(entry), "r"(ba_pa) : "x0");
						} else {
							/* Boot core is an A53: iOS 16K-page XNU cannot
							 * run here. Start it on the first big/A73 core
							 * (DTB reg, 0x0 on M30) via PSCI CPU_ON + PMU
							 * fallback (A40-proven), then power this core off. */
							u64 a73_pc;
							a73_entry_pa = entry;
							a73_boot_args = ba_pa;
							a73_alive = 0;
							__asm__ volatile("adr %0, a73_start" : "=r"(a73_pc));
							fb_band(1190, 0xFFFFFFFFU);
							log_line("[shim] A53 boot core: PSCI CPU_ON A73");
							pstore_flush();
							u64 psci_ver, psci_on;
							psci_ver = smc_call(PSCI_VERSION_fn, 0, 0, 0);
							log_hex("[shim] psci version=", psci_ver);
							psci_on = smc_call(PSCI_CPU_ON_fn, boot_mpidr, a73_pc, ba_pa);
							/* 0 SUCCESS, -1 NOT_SUPPORTED, -2 INVALID_PARAMS,
							 * -3 DENIED, -4 ALREADY_ON, -5 ON_PENDING, -6 INTERNAL */
							log_hex("[shim] psci cpu_on=", psci_on);
							fb_text_hex(3, "PSCI ON", psci_on);
							fb_text_hex(4, "PSCI VER", psci_ver);
							pstore_flush();
							for (int i = 0; i < 100 && a73_alive != 0xA73ULL; i++)
								delay_ms(5);
							if (a73_alive != 0xA73ULL) {
								log_line("[shim] A73 no sign of life, PMU power-on");
								pstore_flush();
								pmu_core_on_a73();
								for (int i = 0; i < 400 && a73_alive != 0xA73ULL; i++)
									delay_ms(5);
							}
							if (a73_alive != 0xA73ULL) {
								fail("[shim] FAIL: A73 did not start");
								return;
							}
							fb_band(1190, 0xFFFFD700U);
							log_line("[shim] A73 alive, watching XNU crumbs");
							pstore_flush();
							/* XNU writes loader_live.crumb at every
							 * loader_checkpoint and cleans it to PoC.
							 * Watch it from this core and append each
							 * new value to pmsg, so the device shows
							 * how far XNU gets (no observer needed). */
							if (g_live_pa) {
								volatile u64 *crumb = (volatile u64 *)(uintptr_t)(g_live_pa + 96);
								u64 m3 = *(volatile u64 *)(uintptr_t)(g_live_pa + 104);
								u64 m4 = *(volatile u64 *)(uintptr_t)(g_live_pa + 120);
								if (m3 == 0x334556494c554e58ULL &&
								    m4 == 0x344556494c554e58ULL) {
									volatile u64 *hb = (volatile u64 *)(uintptr_t)(g_live_pa + 8);
									/* XNU's console log, to read it back too: loader_live.log and
									 * .log_len are kernel VAs, so translate with the same slide. */
									volatile u64 *logp = (volatile u64 *)(uintptr_t)(g_live_pa + 16);
									volatile u64 *lenp = (volatile u64 *)(uintptr_t)(g_live_pa + 24);
									u64 log_pa = 0, len_pa = 0;
									u64 last = ~0ULL, last_hb = ~0ULL;
									int i;
									__asm__ volatile("dc civac, %0" :: "r"(logp) : "memory");
									__asm__ volatile("dc civac, %0" :: "r"(lenp) : "memory");
									__asm__ volatile("dsb sy" ::: "memory");
									/* The fields can already be stale, so only accept a
									 * pointer that is really in the kernel's virtual
									 * window; otherwise log_pa would be garbage and the
									 * cache maintenance below would fault. */
									if (*logp >= 0xfffffff000000000ULL &&
									    *lenp >= 0xfffffff000000000ULL &&
									    *logp + slide >= phys_base &&
									    *logp + slide < phys_base + 0x100000000ULL &&
									    *lenp + slide >= phys_base &&
									    *lenp + slide < phys_base + 0x100000000ULL) {
										log_pa = *logp + slide;
										len_pa = *lenp + slide;
									}
									for (i = 0; i < 6000; i++) {
										u64 c, h;
										__asm__ volatile("dc civac, %0" :: "r"(crumb) : "memory");
										__asm__ volatile("dc civac, %0" :: "r"(hb) : "memory");
										__asm__ volatile("dsb sy" ::: "memory");
										c = *crumb;
										h = *hb;
										/* Only 1..255 are checkpoints: after a
										 * checkpoint the crumb line can be reused
										 * and read as garbage, which must not stop
										 * the watch (later checkpoints overwrite it). */
										/* Checkpoints, and the packed exception marker
										 * ESR<<24|FAR page with a 0xC0 top byte. */
										if (((c >= 1 && c <= 0xFFFF) || (c >> 56) == 0xC0) && c != last) {
											last = c;
											pmsg_append(0x4330334dU, 0x00004252U, c); /* "M30CRB" */
											if ((c >> 56) == 0xC0) {
												fb_text_hex(0, "ESR", (c >> 24) & 0x3FFFFFFFULL);
												fb_text_hex(1, "FAR", (c & 0xFFFFFFULL) << 12);
											} else {
												fb_text_hex(0, "CRB", c);
											}
										}
										if (h != last_hb && (last_hb == ~0ULL || h != ~0ULL)) {
											last_hb = h;
											pmsg_append(0x4830334dU, 0x00005442U, h); /* "M30HBT" */
											fb_text_hex(2, "HBT", h);
										}
										if (c == 64)
											break;
										/* The pointers are cleaned by the kernel at
										 * its checkpoints: retry until they are
										 * readable, then keep them. */
										if (!log_pa && (i % 100) == 99) {
											__asm__ volatile("dc civac, %0" :: "r"(logp) : "memory");
											__asm__ volatile("dc civac, %0" :: "r"(lenp) : "memory");
											__asm__ volatile("dsb sy" ::: "memory");
											if (*logp >= 0xfffffff000000000ULL &&
											    *lenp >= 0xfffffff000000000ULL &&
											    *logp + slide >= phys_base &&
											    *logp + slide < phys_base + 0x100000000ULL &&
											    *lenp + slide >= phys_base &&
											    *lenp + slide < phys_base + 0x100000000ULL) {
												log_pa = *logp + slide;
												len_pa = *lenp + slide;
											}
										}
										delay_ms(10);
									}
									/* Did loader_live move or get reused?  Scan the
									 * kernel's RAM window for the magic and report each
									 * copy with its page, crumb and heartbeat. */
									{
										u64 a, hits = 0;
										for (a = phys_base; a < phys_base + 0x8000000ULL && hits < 4; a += 8) {
											volatile u64 *q = (volatile u64 *)(uintptr_t)a;
											u64 cr, hh;
											if (q[0] != 0x214556494c554e58ULL)
												continue;
											__asm__ volatile("dc civac, %0" :: "r"(q) : "memory");
											__asm__ volatile("dc civac, %0" :: "r"(q + 12) : "memory");
											__asm__ volatile("dc civac, %0" :: "r"(q + 1) : "memory");
											__asm__ volatile("dsb sy" ::: "memory");
											cr = q[12];
											hh = q[1];
											pmsg_append(0x4330334dU, 0x00004e41U, /* "M30CAN" */
											    (((a - phys_base) >> 12) & 0xffff) |
											    ((cr & 0xffff) << 16) |
											    ((hh & 0xffff) << 32) |
											    (hits << 48));
											hits++;
										}
										pmsg_append(0x4330334dU, 0x00004843U, /* "M30CHC" */
										    hits | ((g_live_pa ? 1ULL : 0ULL) << 8) |
										    (((u64)(*crumb) & 0xffff) << 16));
									}
									if (!log_pa) {
										/* Nothing usable: report what the fields held. */
										pmsg_append(0x4c30334dU, 0x00005347U, /* "M30LGS" */
										    ((*logp) & 0xffff) | (((*lenp) & 0xffff) << 16) |
										    ((u64)(*logp ? 1 : 0) << 32) | ((u64)(*lenp ? 1 : 0) << 33));
									}
									/* Dump the tail of XNU's console log as "M30LOG"
									 * records (8 text bytes each) so the kernel's own
									 * messages, not just the crumb, come back. */
									if (log_pa && len_pa) {
										u32 len, ring_at = 0, total, end, n, base;
										int ring, j, wb = 0;
										u64 word = 0;
										__asm__ volatile("dc civac, %0" :: "r"((void *)(uintptr_t)len_pa) : "memory");
										__asm__ volatile("dsb sy" ::: "memory");
										len = *(volatile u32 *)(uintptr_t)len_pa;
										if (len > 0x200000u)
											len = 0;
										ring = len > 0x40000u;
										if (ring) {
											volatile u64 *rap = (volatile u64 *)(uintptr_t)(g_live_pa + 32);
											__asm__ volatile("dc civac, %0" :: "r"(rap) : "memory");
											__asm__ volatile("dsb sy" ::: "memory");
											if (*rap >= 0xfffffff000000000ULL &&
											    *rap + slide >= phys_base &&
											    *rap + slide < phys_base + 0x100000000ULL) {
												u64 ra_pa = *rap + slide;
												__asm__ volatile("dc civac, %0" :: "r"((void *)(uintptr_t)ra_pa) : "memory");
												__asm__ volatile("dsb sy" ::: "memory");
												ring_at = *(volatile u32 *)(uintptr_t)ra_pa;
												if (ring_at >= 0x100000u)
													ring_at = 0;
											}
										}
										total = ring ? 0x100000u : len;
										end = ring ? ring_at : len;
										base = ring ? 0x40000u : 0;
										n = end < 2048u ? end : 2048u;
										if (n) {
											if (ring) {
												u32 a;
												for (a = 0; a < total; a += 64)
													__asm__ volatile("dc civac, %0" :: "r"((void *)(uintptr_t)(log_pa + base + a)) : "memory");
											} else {
												u64 a, s = (u64)(end - n) & ~63ULL;
												for (a = s; a < end; a += 64)
													__asm__ volatile("dc civac, %0" :: "r"((void *)(uintptr_t)(log_pa + a)) : "memory");
											}
											__asm__ volatile("dsb sy" ::: "memory");
											for (j = 0; j < (int)n; j++) {
												u32 idx = ring ? (end + total - n + (u32)j) % total : end - n + (u32)j;
												word |= (u64)(*(volatile unsigned char *)(uintptr_t)(log_pa + base + idx)) << (8 * wb);
												if (++wb == 8) {
													pmsg_append(0x4c30334dU, 0x0000474fU, word); /* "M30LOG" */
													word = 0;
													wb = 0;
												}
											}
											if (wb)
												pmsg_append(0x4c30334dU, 0x0000474fU, word);
										}
									}
									/* Coherent trace ring: the last records XNU wrote to the dedicated page. */
									{ 
										volatile u64 *tp = (volatile u64 *)(uintptr_t)(g_trace_va ? g_trace_va + slide : 0);
										u64 head, sq, first;
										__asm__ volatile("dc civac, %0" :: "r"(tp) : "memory");
										__asm__ volatile("dsb sy" ::: "memory");
										head = tp[0];
										if (head > 0 && head <= (1ULL << 40)) {
											first = head > 31 ? head - 31 : 1;
											for (sq = first; sq <= head; sq++) {
												volatile u64 *e = tp + 8 + (sq & 31) * 4;
												__asm__ volatile("dc civac, %0" :: "r"(e) : "memory");
												__asm__ volatile("dc civac, %0" :: "r"(e + 3) : "memory");
												__asm__ volatile("dsb sy" ::: "memory");
												if (e[0] == sq && e[3] == ~sq) {
													pmsg_append(0x5430334dU, 0x00005351U, sq); /* "M30TSQ" */
													pmsg_append(0x5430334dU, 0x00004352U, e[1]); /* "M30TRC" */
												}
											}
										}
									}
								} else {
									log_line("[shim] live layout mismatch, no crumb watch");
									pstore_flush();
								}
							}
							(void)smc_call(PSCI_CPU_OFF_fn, 0, 0, 0);
							for (;;) { __asm__ volatile("wfe"); }
						}
					}
				}
			}
		}
	}
	fail("[shim] FAIL: unreachable");
}
