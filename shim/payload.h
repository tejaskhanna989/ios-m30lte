/*
 * M30LTXNU payload format and pure validation.
 *
 * This header is deliberately free of I/O and architecture-specific code so
 * the exact same validation runs in the freestanding shim and in host tests.
 *
 * Payload layout (little endian, offsets from payload start):
 *   0x000  char  magic[8] = "M30LTXNU"
 *   0x008  u32   version = 1
 *   0x00c  u32   nsegs
 *   0x010  u64   virt_base       kernel VA that maps to phys_base
 *   0x018  u64   entry_va        LC_UNIXTHREAD pc
 *   0x020  u64   adt_off         offset of the ADT inside the payload
 *   0x028  u64   adt_size
 *   0x030  u64   kernel_end_va   end of the highest segment (page aligned, VA)
 *   0x038  u64   phys_base       kernel-managed RAM base (PA)
 *   0x040  u64   mem_size        kernel-managed RAM size
 *   0x048  char  cmdline[1024]   NUL-terminated boot command line
 *   0x448  seg[nsegs] { u64 vmaddr, vmsize, file_off, file_size }
 *
 * MAX_SEGS bounds the pointer-free segment table so a malformed payload
 * cannot make validation or the copy loop unbounded.
 */
#pragma once
#include <stdint.h>

#define M30_PAYLOAD_MAGIC0	'M'
#define M30_PAYLOAD_VERSION	1u
#define M30_PAYLOAD_CMDLINE	1024u	/* matches pexpert/pexpert/arm64/boot.h */
#define M30_PAYLOAD_CMD_OFF	0x48u
#define M30_PAYLOAD_SEG_OFF	(M30_PAYLOAD_CMD_OFF + M30_PAYLOAD_CMDLINE)	/* 0x448 */
#define M30_PAYLOAD_PAGE	0x4000u
#define M30_PAYLOAD_MAX_SEGS	64u

struct payload_seg {
	uint64_t vmaddr, vmsize, file_off, file_size;
};

struct payload {
	char magic[8];
	uint32_t version, nsegs;
	uint64_t virt_base, entry_va, adt_off, adt_size, kernel_end;
	uint64_t phys_base, mem_size;
	char cmdline[M30_PAYLOAD_CMDLINE];
	struct payload_seg segs[];
};

/* Where the validated payload says things must be placed. All physical. */
struct payload_layout {
	uint64_t payload_pa;	/* start of the payload in the ABL ramdisk */
	uint64_t payload_len;	/* bytes available at payload_pa */
	uint64_t adt_pa;	/* ADT destination */
	uint64_t bootargs_pa;	/* boot_args page destination */
	uint64_t top;		/* bootargs_pa + 16 KiB */
	uint64_t kernel_end_pa;	/* end of the highest kernel segment (PA) */
};

static inline int m30_add_overflow(uint64_t a, uint64_t b, uint64_t *out)
{
	if (a > UINT64_MAX - b)
		return 1;
	*out = a + b;
	return 0;
}

static inline int m30_magic_ok(const char *m)
{
	static const char want[8] = {
		'M', '3', '0', 'L', 'T', 'X', 'N', 'U'
	};
	for (int i = 0; i < 8; i++)
		if (m[i] != want[i])
			return 0;
	return 1;
}

/*
 * Validate every property the loader relies on. Returns NULL on success and a
 * static reason string on failure. Performs no reads outside the struct
 * fields it is given; callers must ensure the header itself is readable.
 */
static inline const char *
m30_payload_validate(const struct payload *p, uint64_t payload_pa,
		     uint64_t payload_len, struct payload_layout *out)
{
	uint64_t hdr_len, win_end, va_end, rel, adt_pa, ba_pa, top;
	uint64_t max_seg_end = 0;

	if (payload_len < sizeof(struct payload))
		return "payload shorter than header";
	if (payload_pa & 7u)
		return "payload not 8-byte aligned";
	if (!m30_magic_ok(p->magic))
		return "no M30LTXNU payload";
	if (p->version != M30_PAYLOAD_VERSION)
		return "bad payload version";
	if (p->nsegs == 0 || p->nsegs > M30_PAYLOAD_MAX_SEGS)
		return "bad segment count";

	/* Header + segment table must fit. */
	if (m30_add_overflow(M30_PAYLOAD_SEG_OFF,
			     (uint64_t)p->nsegs * sizeof(struct payload_seg),
			     &hdr_len))
		return "segment table overflow";
	if (hdr_len > payload_len)
		return "segment table beyond payload";

	/* ADT source range must fit and be aligned. */
	if ((p->adt_off & 7u) || p->adt_size == 0)
		return "bad ADT offset/size";
	if (m30_add_overflow(p->adt_off, p->adt_size, &va_end))
		return "ADT range overflow";
	if (va_end > payload_len)
		return "ADT beyond payload";

	/* Memory window must be sane and non-wrapping. */
	if (p->phys_base == 0 || p->mem_size == 0)
		return "zero RAM window";
	if ((p->phys_base & 7u) || (p->virt_base & 7u))
		return "unaligned RAM window";
	if (m30_add_overflow(p->phys_base, p->mem_size, &win_end))
		return "RAM window overflow";

	/* The payload's declared kernel end must be inside the window. */
	if (p->kernel_end <= p->virt_base)
		return "kernel_end below virt_base";
	if (m30_add_overflow(p->virt_base, p->mem_size, &va_end))
		return "virt window overflow";
	if (p->kernel_end > va_end)
		return "kernel_end outside RAM window";
	if (p->kernel_end & (M30_PAYLOAD_PAGE - 1u))
		return "kernel_end not page aligned";

	/* Entry must be inside the kernel window. */
	if (p->entry_va < p->virt_base || p->entry_va >= p->kernel_end)
		return "entry outside kernel window";

	for (uint32_t i = 0; i < p->nsegs; i++) {
		const struct payload_seg *s = &p->segs[i];
		uint64_t src_end, seg_end, seg_dst, seg_dst_end;

		if (s->vmsize == 0)
			return "zero-size segment";
		if (s->file_size > s->vmsize)
			return "segment file_size > vmsize";
		if (m30_add_overflow(s->file_off, s->file_size, &src_end))
			return "segment source overflow";
		if (src_end > payload_len)
			return "segment source beyond payload";
		if (s->vmaddr < p->virt_base)
			return "segment below virt_base";
		if (m30_add_overflow(s->vmaddr, s->vmsize, &seg_end))
			return "segment end overflow";
		if (seg_end > p->kernel_end)
			return "segment beyond kernel_end";
		if (seg_end > max_seg_end)
			max_seg_end = seg_end;

		/* PA = phys_base + (vmaddr - virt_base), computed without wrap. */
		rel = s->vmaddr - p->virt_base;
		if (m30_add_overflow(p->phys_base, rel, &seg_dst))
			return "segment PA overflow";
		if (m30_add_overflow(seg_dst, s->vmsize, &seg_dst_end))
			return "segment PA end overflow";
		if (seg_dst_end > win_end)
			return "segment outside RAM window";

		/* Destination segments must not overlap each other. */
		for (uint32_t j = 0; j < i; j++) {
			const struct payload_seg *t = &p->segs[j];
			uint64_t t_rel = t->vmaddr - p->virt_base;
			uint64_t t_dst, t_dst_end;
			if (m30_add_overflow(p->phys_base, t_rel, &t_dst) ||
			    m30_add_overflow(t_dst, t->vmsize, &t_dst_end))
				return "segment PA overflow";
			if (seg_dst < t_dst_end && t_dst < seg_dst_end)
				return "segment destinations overlap";
		}
	}

	/* kernel_end must cover every segment (mkpayload page-aligns it). */
	if (p->kernel_end < max_seg_end)
		return "kernel_end below highest segment";

	/* Entry must fall inside a copied segment, not a hole. */
	{
		int found = 0;
		for (uint32_t i = 0; i < p->nsegs; i++) {
			const struct payload_seg *s = &p->segs[i];
			if (p->entry_va >= s->vmaddr &&
			    p->entry_va < s->vmaddr + s->vmsize) {
				found = 1;
				break;
			}
		}
		if (!found)
			return "entry not in a segment";
	}

	/* ADT and boot_args sit after the kernel, still inside the RAM window. */
	rel = p->kernel_end - p->virt_base;
	if (m30_add_overflow(p->phys_base, rel, &adt_pa))
		return "ADT PA overflow";
	if (m30_add_overflow(adt_pa, p->adt_size, &va_end))
		return "ADT PA end overflow";
	if (va_end > win_end)
		return "ADT outside RAM window";
	ba_pa = (va_end + (M30_PAYLOAD_PAGE - 1u)) & ~(uint64_t)(M30_PAYLOAD_PAGE - 1u);
	if (ba_pa < va_end)
		return "boot_args alignment overflow";
	if (m30_add_overflow(ba_pa, M30_PAYLOAD_PAGE, &top))
		return "boot_args overflow";
	if (top > win_end)
		return "boot_args outside RAM window";

	out->payload_pa = payload_pa;
	out->payload_len = payload_len;
	out->adt_pa = adt_pa;
	out->bootargs_pa = ba_pa;
	out->top = top;
	out->kernel_end_pa = adt_pa;
	return 0;
}
