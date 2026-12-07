/*
 * Just enough flattened-device-tree parsing to find what ABL put in
 * /chosen (initrd location). Big-endian, 4-byte aligned tokens.
 *
 * Every walk is bounded by the FDT's own totalsize so a malformed or
 * truncated tree cannot run off into Device memory.
 */
#include "fdt.h"

#define FDT_MAGIC	0xd00dfeed
#define FDT_BEGIN_NODE	1
#define FDT_END_NODE	2
#define FDT_PROP	3
#define FDT_NOP		4
#define FDT_END		9

static uint32_t be32(uintptr_t a)
{
	return __builtin_bswap32(*(volatile uint32_t *)a);
}

/* Compare the NUL-terminated string at s (not past limit) with a literal. */
static int cstr_eq(const char *s, uintptr_t limit, const char *lit)
{
	while ((uintptr_t)s < limit) {
		char c = *s;
		if (c != *lit)
			return 0;
		if (c == '\0')
			return 1;
		s++;
		lit++;
	}
	return 0;
}

static uintptr_t align4(uintptr_t a)
{
	return (a + 3) & ~3UL;
}

int fdt_chosen_u64(uintptr_t fdt, const char *prop, uint64_t *out)
{
	uint32_t total, off_struct, off_strings;
	uintptr_t end, p, strings;
	int depth = 0, in_chosen = 0;

	if (!fdt || (fdt & 3u))
		return 0;
	if (be32(fdt) != FDT_MAGIC)
		return 0;
	total = be32(fdt + 4);
	if (total < 40)
		return 0;
	end = fdt + total;
	if (end < fdt)
		return 0;

	off_struct = be32(fdt + 8);
	off_strings = be32(fdt + 12);
	if (off_struct >= total || off_strings >= total)
		return 0;
	p = fdt + off_struct;
	strings = fdt + off_strings;

	for (;;) {
		uint32_t tok;

		if (p + 4 > end)
			return 0;
		tok = be32(p);
		p += 4;
		switch (tok) {
		case FDT_BEGIN_NODE: {
			uintptr_t name = p;
			while (p < end && *(volatile char *)p)
				p++;
			if (p >= end)
				return 0;
			depth++;
			/* Root is depth 1; direct children (including chosen) depth 2. */
			if (depth == 2)
				in_chosen = cstr_eq((const char *)name, end, "chosen");
			p = align4(p + 1);
			break;
		}
		case FDT_END_NODE:
			if (depth == 2 && in_chosen)
				return 0;	/* left /chosen without the property */
			depth--;
			if (depth < 0)
				return 0;
			break;
		case FDT_PROP: {
			uint32_t len, nameoff;
			uintptr_t val;

			if (p + 8 > end)
				return 0;
			len = be32(p);
			nameoff = be32(p + 4);
			val = p + 8;
			if (val + len < val || val + len > end)
				return 0;
			if (in_chosen) {
				uintptr_t nm = strings + nameoff;
				if (nm < strings || nm >= end)
					return 0;
				if (cstr_eq((const char *)nm, end, prop)) {
					if (len == 4)
						*out = be32(val);
					else if (len == 8)
						*out = (uint64_t)be32(val) << 32 |
						       be32(val + 4);
					else
						return 0;
					return 1;
				}
			}
			p = align4(val + len);
			break;
		}
		case FDT_NOP:
			break;
		default:	/* FDT_END or garbage */
			return 0;
		}
	}
}
