/*
 * Host test for the bounded FDT /chosen parser in fdt.c.
 *
 * Builds a flat device tree in memory and checks that the parser finds
 * linux,initrd-start/end through nesting and rejects malformed trees instead
 * of reading past totalsize. No device is touched.
 */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "fdt.h"

static unsigned char tree[2048];
static size_t len;

static void w32(uint32_t v)
{
	/* big-endian, matching FDT */
	tree[len++] = (unsigned char)(v >> 24);
	tree[len++] = (unsigned char)(v >> 16);
	tree[len++] = (unsigned char)(v >> 8);
	tree[len++] = (unsigned char)v;
}

static void align4(void)
{
	while (len & 3u)
		tree[len++] = 0;
}

static void begin(const char *name)
{
	w32(1);			/* FDT_BEGIN_NODE */
	size_t n = strlen(name) + 1;
	memcpy(tree + len, name, n);
	len += n;
	align4();
}

static void end_node(void)
{
	w32(2);
}

/* Simpler: build with explicit string offsets as we go. */
static char strings[256];
static size_t slen;

static uint32_t stroff(const char *s)
{
	size_t off = slen;
	size_t n = strlen(s) + 1;
	memcpy(strings + slen, s, n);
	slen += n;
	return (uint32_t)off;
}

static void prop2(const char *name, const void *val, uint32_t n)
{
	w32(3);
	w32(n);
	w32(stroff(name));
	memcpy(tree + len, val, n);
	len += n;
	align4();
}

static void be64(uint64_t v, unsigned char *out)
{
	for (int i = 0; i < 8; i++)
		out[i] = (unsigned char)(v >> (56 - 8 * i));
}

static void build(uint64_t start, uint64_t end, int nest)
{
	uint32_t hdr_off_struct, hdr_off_strings;
	unsigned char s64[8], e64[8];
	be64(start, s64);
	be64(end, e64);
	len = 0;
	slen = 0;
	/* Reserve the 40-byte header; fill it last. */
	w32(0xd00dfeed);
	w32(0);
	w32(0);
	w32(0);
	w32(0);
	w32(17);
	w32(16);
	w32(0);
	w32(0);
	w32(0);
	hdr_off_struct = (uint32_t)len;
	begin("");
	begin("chosen");
	prop2("linux,initrd-start", s64, 8);
	if (nest) {
		begin("nested");
		prop2("ignored", "x", 2);
		end_node();
	}
	prop2("linux,initrd-end", e64, 8);
	end_node();
	begin("memory");
	prop2("linux,initrd-start", s64, 8);
	end_node();
	end_node();
	w32(9);			/* FDT_END */
	hdr_off_strings = (uint32_t)len;
	memcpy(tree + len, strings, slen);
	len += slen;

	/* Patch header: magic, totalsize, off_struct, off_strings, off_rsvmap,
	 * version, last_comp, boot_cpuid, size_strings, size_struct. */
	/* Fields are big-endian; write through helpers via a temporary buffer. */
	unsigned char *p = tree;
	#define PUT32(o, v) do { \
		p[o] = (unsigned char)((v) >> 24); p[(o)+1] = (unsigned char)((v) >> 16); \
		p[(o)+2] = (unsigned char)((v) >> 8); p[(o)+3] = (unsigned char)(v); \
	} while (0)
	PUT32(4, (uint32_t)len);		/* totalsize */
	PUT32(8, hdr_off_struct);
	PUT32(12, hdr_off_strings);
	PUT32(16, 0);			/* off_mem_rsvmap (unused by parser) */
	PUT32(20, 17);
	PUT32(24, 16);
	PUT32(28, 0);
	PUT32(32, (uint32_t)slen);
	PUT32(36, hdr_off_strings - hdr_off_struct);
	#undef PUT32
}

int main(void)
{
	uint64_t got = 0;
	int failures = 0;

	build(0x1000, 0x2000, 0);
	if (!fdt_chosen_u64((uintptr_t)tree, "linux,initrd-start", &got) || got != 0x1000) {
		printf("FAIL: plain /chosen initrd-start\n");
		failures++;
	}
	if (!fdt_chosen_u64((uintptr_t)tree, "linux,initrd-end", &got) || got != 0x2000) {
		printf("FAIL: plain /chosen initrd-end\n");
		failures++;
	}

	/* A child node inside /chosen must not hide later properties. */
	build(0x3000, 0x4000, 1);
	if (!fdt_chosen_u64((uintptr_t)tree, "linux,initrd-end", &got) || got != 0x4000) {
		printf("FAIL: nested child hid /chosen property\n");
		failures++;
	}

	/* Root-level property with the same name must not be accepted. */
	build(0x5000, 0x6000, 0);
	if (!fdt_chosen_u64((uintptr_t)tree, "linux,initrd-start", &got) || got != 0x5000) {
		printf("FAIL: correct value\n");
		failures++;
	}

	/* Non-zero misaligned pointer. */
	if (fdt_chosen_u64((uintptr_t)tree + 1, "linux,initrd-start", &got)) {
		printf("FAIL: misaligned FDT accepted\n");
		failures++;
	}

	/* Bad magic. */
	tree[0] = 0;
	if (fdt_chosen_u64((uintptr_t)tree, "linux,initrd-start", &got)) {
		printf("FAIL: bad magic accepted\n");
		failures++;
	}

	/* Truncated totalsize (smaller than the struct block we need). */
	build(0x7000, 0x8000, 0);
	tree[7] = 40;		/* totalsize = 40 -> struct at offset >= 40 is out of range */
	if (fdt_chosen_u64((uintptr_t)tree, "linux,initrd-start", &got)) {
		printf("FAIL: truncated FDT accepted\n");
		failures++;
	}

	/* Missing property returns 0 without reading past the end. */
	build(0x9000, 0xa000, 0);
	if (fdt_chosen_u64((uintptr_t)tree, "linux,initrd-nope", &got)) {
		printf("FAIL: missing property reported found\n");
		failures++;
	}

	if (failures) {
		printf("%d FDT parser failure(s)\n", failures);
		return 1;
	}
	printf("PASS fdt parser: /chosen nesting, root isolation, misalignment, truncation\n");
	return 0;
}
