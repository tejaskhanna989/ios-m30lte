/*
 * Host test for the pure M30LTXNU payload validator in payload.h.
 *
 * The same code is compiled into the freestanding shim, so a malformed
 * payload that passes here would be accepted on the device. This exercises
 * truncation, alignment, segment bounds, destination overlap, entry
 * placement, and ADT/boot_args fit. No device is touched.
 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "payload.h"

static int failures;

#define CHECK(cond, msg) do { \
	if (!(cond)) { \
		printf("FAIL %s:%d %s\n", __FILE__, __LINE__, msg); \
		failures++; \
	} \
} while (0)

#define PA 0x80000000ULL
#define PLEN 0x100000ULL
#define VBASE 0xfffffff006000000ULL
#define KEND (VBASE + 0x800000ULL)

static struct payload *mk(uint32_t nsegs)
{
	struct payload *p = calloc(1, sizeof(struct payload) + nsegs * sizeof(struct payload_seg));
	memcpy(p->magic, "M30LTXNU", 8);
	p->version = M30_PAYLOAD_VERSION;
	p->nsegs = nsegs;
	p->virt_base = VBASE;
	p->entry_va = VBASE + 0x1000;
	p->phys_base = PA;
	p->mem_size = 0x3D900000ULL;
	p->kernel_end = KEND;
	p->adt_off = 0x80000;
	p->adt_size = 0x27C4;
	p->segs[0].vmaddr = VBASE;
	p->segs[0].vmsize = 0x2000;
	p->segs[0].file_off = 0x1000;
	p->segs[0].file_size = 0x2000;
	return p;
}

static const char *val(struct payload *p)
{
	static struct payload_layout lay;
	return m30_payload_validate(p, PA, PLEN, &lay);
}

int main(void)
{
	struct payload *p;
	struct payload_layout lay;

	/* Positive control. */
	p = mk(1);
	CHECK(val(p) == NULL, "valid payload rejected");
	CHECK(m30_payload_validate(p, PA, PLEN, &lay) == NULL, "valid payload rejected");
	CHECK(lay.adt_pa == PA + (KEND - VBASE), "ADT placement wrong");
	CHECK(lay.bootargs_pa >= lay.adt_pa + 0x27C4, "boot args overlap ADT");
	CHECK(lay.top > lay.bootargs_pa, "boot args top wrong");
	free(p);

	/* Truncated header. */
	p = mk(1);
	CHECK(m30_payload_validate(p, PA, 16, &lay) != NULL, "short payload accepted");
	free(p);

	/* Bad magic. */
	p = mk(1);
	p->magic[0] = 'X';
	CHECK(val(p) != NULL, "bad magic accepted");
	free(p);

	/* Bad version. */
	p = mk(1);
	p->version = 2;
	CHECK(val(p) != NULL, "bad version accepted");
	free(p);

	/* Zero and excessive segment counts. */
	p = mk(1);
	p->nsegs = 0;
	CHECK(val(p) != NULL, "zero nsegs accepted");
	free(p);
	p = mk(1);
	p->nsegs = M30_PAYLOAD_MAX_SEGS + 1;
	CHECK(val(p) != NULL, "oversized nsegs accepted");
	free(p);

	/* Unaligned payload base. */
	p = mk(1);
	CHECK(m30_payload_validate(p, PA | 1u, PLEN, &lay) != NULL,
	      "unaligned payload accepted");
	free(p);

	/* Segment table beyond payload. */
	p = mk(M30_PAYLOAD_MAX_SEGS);
	CHECK(m30_payload_validate(p, PA, 0x100, &lay) != NULL,
	      "truncated segment table accepted");
	free(p);

	/* file_size > vmsize. */
	p = mk(1);
	p->segs[0].file_size = p->segs[0].vmsize + 1;
	CHECK(val(p) != NULL, "file_size > vmsize accepted");
	free(p);

	/* Segment source out of payload. */
	p = mk(1);
	p->segs[0].file_off = PLEN - 0x100;
	p->segs[0].file_size = 0x2000;
	CHECK(val(p) != NULL, "segment source beyond payload accepted");
	free(p);

	/* Segment above kernel_end. */
	p = mk(1);
	p->segs[0].vmsize = 0x2000000;
	CHECK(val(p) != NULL, "segment beyond kernel_end accepted");
	free(p);

	/* Segment destination overlap. */
	p = mk(2);
	p->segs[1] = p->segs[0];
	p->segs[1].vmaddr = p->segs[0].vmaddr + 0x1000;
	p->segs[1].file_off = 0x4000;
	CHECK(val(p) != NULL, "overlapping segment destinations accepted");
	free(p);

	/* Adjacent segments are allowed. */
	p = mk(2);
	p->segs[1] = p->segs[0];
	p->segs[1].vmaddr = p->segs[0].vmaddr + p->segs[0].vmsize;
	p->segs[1].file_off = 0x4000;
	CHECK(val(p) == NULL, "adjacent segments rejected");
	free(p);

	/* Entry outside every segment. */
	p = mk(1);
	p->entry_va = VBASE + 0x100000;
	CHECK(val(p) != NULL, "entry in a hole accepted");
	free(p);

	/* ADT range outside payload. */
	p = mk(1);
	p->adt_off = PLEN - 8;
	p->adt_size = 0x27C4;
	CHECK(val(p) != NULL, "ADT beyond payload accepted");
	free(p);

	/* Unaligned ADT offset. */
	p = mk(1);
	p->adt_off = 0x80001;
	CHECK(val(p) != NULL, "unaligned ADT accepted");
	free(p);

	/* Zero RAM window. */
	p = mk(1);
	p->mem_size = 0;
	CHECK(val(p) != NULL, "zero RAM window accepted");
	free(p);

	/* RAM window that would wrap. */
	p = mk(1);
	p->phys_base = UINT64_MAX - 0x1000;
	CHECK(val(p) != NULL, "wrapping RAM window accepted");
	free(p);

	/* kernel_end unaligned. */
	p = mk(1);
	p->kernel_end = KEND + 1;
	CHECK(val(p) != NULL, "unaligned kernel_end accepted");
	free(p);

	/* kernel_end below the highest segment. */
	p = mk(1);
	p->kernel_end = VBASE + 0x4000;	/* seg ends at VBASE+0x2000, ok; shrink below seg */
	p->segs[0].vmsize = 0x8000;
	CHECK(val(p) != NULL, "kernel_end below segment accepted");
	free(p);

	/* ADT / boot_args pushed outside the RAM window by a huge ADT. */
	p = mk(1);
	p->kernel_end = VBASE + p->mem_size - 0x2000;
	p->adt_size = 0x4000;
	p->adt_off = 0x1000;
	p->segs[0].vmsize = 0x1000;
	p->segs[0].file_size = 0x1000;
	p->segs[0].file_off = 0x2000;
	CHECK(val(p) != NULL, "boot args outside RAM window accepted");
	free(p);

	if (failures) {
		printf("%d payload validator failure(s)\n", failures);
		return 1;
	}
	printf("PASS payload validator: malformed/truncated/overlap/bounds/ADT cases rejected\n");
	return 0;
}
