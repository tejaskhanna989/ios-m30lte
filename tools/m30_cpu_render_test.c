/*
 * Host tests for the M30 CPU renderer core (M30CPURenderCore.h).
 * Compiled and run by tools/test_m30_cpu_render.py; not part of the kernel.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "M30CPURenderCore.h"

static int failures;

#define CHECK(cond, ...) do { \
	if (!(cond)) { \
		failures++; \
		printf("FAIL %s:%d: ", __FILE__, __LINE__); \
		printf(__VA_ARGS__); \
		printf("\n"); \
	} \
} while (0)

static uint32_t
pattern(int x, int y)
{
	return m30c_px((uint8_t)(x * 7 + y), (uint8_t)(y * 5), (uint8_t)(x ^ y),
	    (uint8_t)(0x80 + ((x + y) & 0x7f)));
}

static void
test_pixel_output(void)
{
	uint32_t buf[16];
	memset(buf, 0, sizeof(buf));
	uint64_t n = m30c_blit(buf, 4, 4, 4, (const uint32_t *)buf, 0, 0, 0,
	    0, 0, 0, 0, 0);
	CHECK(n == 0, "empty rect must write nothing");

	uint32_t src[4] = { m30c_px(1, 2, 3, 4), m30c_px(5, 6, 7, 8),
			   m30c_px(9, 10, 11, 12), m30c_px(13, 14, 15, 16) };
	n = m30c_blit(buf, 4, 4, 4, src, 2, 2, 2, 1, 1, 2, 2, 0);
	CHECK(n == 4, "2x2 opaque blit wrote %llu", (unsigned long long)n);
	CHECK(buf[1 * 4 + 1] == src[0], "pixel (1,1) exact");
	CHECK(buf[1 * 4 + 2] == src[1], "pixel (2,1) exact");
	CHECK(buf[2 * 4 + 1] == src[2], "pixel (1,2) exact");
	CHECK(buf[2 * 4 + 2] == src[3], "pixel (2,2) exact");
	CHECK(buf[0] == 0, "untouched pixel stays zero");
}

static void
test_blending(void)
{
	uint32_t dst = m30c_px(10, 20, 30, 255);
	CHECK(m30c_blend_px(dst, m30c_px(200, 100, 50, 0)) == dst,
	    "alpha 0 is a no-op");
	CHECK(m30c_blend_px(dst, m30c_px(200, 100, 50, 255)) ==
	    m30c_px(200, 100, 50, 255), "alpha 255 replaces");
	uint32_t half = m30c_blend_px(m30c_px(0, 0, 0, 255),
	    m30c_px(255, 255, 255, 128));
	CHECK((half & 0xff) >= 127 && (half & 0xff) <= 129,
	    "50%% white over black is ~128, got %u", half & 0xff);

	uint32_t buf[4] = { dst, dst, dst, dst };
	uint32_t src[4] = { m30c_px(255, 0, 0, 128), m30c_px(0, 0, 0, 0),
			    m30c_px(0, 255, 0, 64), m30c_px(0, 0, 255, 255) };
	m30c_blit(buf, 2, 2, 2, src, 2, 2, 2, 0, 0, 2, 2, 1);
	CHECK(m30c_alpha(buf[0]) == 255, "blended alpha stays opaque");
	CHECK(buf[1] == dst, "transparent source leaves dst");
	CHECK(buf[3] == m30c_px(0, 0, 255, 255), "opaque source wins");
	uint8_t g = (uint8_t)(buf[2] >> 8);
	CHECK(g > 0 && g < 255, "partial green blend, got %u", g);
}

static void
test_clipping(void)
{
	uint32_t dst[4 * 3];
	memset(dst, 0, sizeof(dst));
	uint32_t src[4 * 4];
	for (int i = 0; i < 16; i++) {
		src[i] = m30c_px(255, 255, 255, 255);
	}
	/* origin off the top-left: only the overlapping 2x2 lands at (0,0) */
	uint64_t n = m30c_blit(dst, 4, 3, 4, src, 4, 4, 4, -2, -2, 4, 4, 0);
	CHECK(n == 4, "clipped top-left wrote %llu", (unsigned long long)n);
	CHECK(dst[0] == src[0] && dst[3] == 0, "clipped row");
	/* right/bottom overflow */
	n = m30c_blit(dst, 4, 3, 4, src, 4, 4, 4, 2, 1, 4, 4, 0);
	CHECK(n == 2 * 2, "clipped bottom-right wrote %llu", (unsigned long long)n);
	/* fully outside */
	n = m30c_blit(dst, 4, 3, 4, src, 4, 4, 4, 10, 10, 4, 4, 0);
	CHECK(n == 0, "fully outside writes nothing");
}

static void
test_stride_and_multilayer(void)
{
	uint32_t dst[3 * 2 + 1];  /* stride 4, 3 wide, 2 tall */
	memset(dst, 0, sizeof(dst));
	uint32_t base[4] = { 0, 0, 0, 0 };
	uint32_t layer1[1] = { m30c_px(255, 0, 0, 255) };
	uint32_t layer2[1] = { m30c_px(0, 255, 0, 128) };

	m30c_blit(dst, 3, 2, 4, base, 2, 2, 2, 0, 0, 2, 2, 0);
	m30c_blit(dst, 3, 2, 4, layer1, 1, 1, 1, 1, 0, 1, 1, 1);
	CHECK(dst[0 * 4 + 1] == layer1[0], "layer 1 at stride offset");
	m30c_blit(dst, 3, 2, 4, layer2, 1, 1, 1, 1, 0, 1, 1, 1);
	uint32_t top = dst[1];
	CHECK((top >> 8 & 0xff) > 0,
	    "layer 2 blended over layer 1: 0x%x", top);
	CHECK(dst[3] == 0, "stride padding untouched");
}

static void
test_presentation_and_sync(void)
{
	int w = 5, h = 4, stride = 6;
	uint32_t front[6 * 4], back[6 * 4];
	memset(front, 0, sizeof(front));
	for (int y = 0; y < h; y++) {
		for (int x = 0; x < w; x++) {
			back[y * stride + x] = pattern(x, y);
		}
	}
	uint64_t before = m30c_checksum(front, w, h, stride);
	uint64_t bytes = m30c_present(front, back, w, h, stride);
	CHECK(bytes == (uint64_t)w * h * 4, "presented bytes");
	uint64_t after = m30c_checksum(front, w, h, stride);
	CHECK(after != before, "checksum changes after presentation");
	CHECK(after == m30c_checksum(back, w, h, stride),
	    "front matches back after sync");
	for (int y = 0; y < h; y++) {
		CHECK(front[y * stride + w] == 0, "presentation respects width");
	}
}

static void
test_format_edge_cases(void)
{
	CHECK(m30c_px(0xaa, 0xbb, 0xcc, 0xdd) == 0xddccbbaa, "BGRA memory order");
	CHECK(m30c_alpha(0xddccbbaa) == 0xdd, "alpha byte");
	uint32_t buf[1] = { 0 };
	CHECK(m30c_checksum(buf, 1, 1, 1) != 0, "checksum of one pixel");
}

static void
test_overlapping_layers(void)
{
	/* opaque base, then two overlapping translucent layers */
	uint32_t fb[8 * 4];
	for (int i = 0; i < 8 * 4; i++) {
		fb[i] = m30c_px(0, 0, 0, 255);
	}
	uint32_t red[2 * 2], blue[2 * 2];
	for (int i = 0; i < 4; i++) {
		red[i] = m30c_px(0, 0, 255, 128);   /* BGRA: red */
		blue[i] = m30c_px(255, 0, 0, 128);  /* BGRA: blue */
	}
	m30c_blit(fb, 8, 4, 8, red, 2, 2, 2, 1, 1, 2, 2, 1);
	uint32_t once = fb[1 * 8 + 1];
	CHECK((once >> 16 & 0xff) > 0, "red component after first layer");
	m30c_blit(fb, 8, 4, 8, blue, 2, 2, 2, 2, 2, 2, 2, 1);
	uint32_t twice = fb[2 * 8 + 2];
	CHECK(once != twice, "overlapping layer changes the pixel");
	CHECK((twice & 0xff) > 0 && (twice >> 16 & 0xff) > 0,
	    "both layers contribute: 0x%x", twice);
	CHECK(fb[0] == m30c_px(0, 0, 0, 255), "outside layers stays base");
}

static void
test_transparent_overlay(void)
{
	uint32_t fb[4] = { m30c_px(1, 2, 3, 255), m30c_px(4, 5, 6, 255),
			   m30c_px(7, 8, 9, 255), m30c_px(10, 11, 12, 255) };
	uint32_t clear[4] = { 0, 0, 0, 0 };
	uint64_t n = m30c_blit(fb, 2, 2, 2, clear, 2, 2, 2, 0, 0, 2, 2, 1);
	CHECK(n == 4, "fully transparent layer still visits pixels");
	CHECK(fb[0] == m30c_px(1, 2, 3, 255) && fb[3] == m30c_px(10, 11, 12, 255),
	    "alpha 0 leaves every pixel unchanged");
}

static void
test_clipped_presentation(void)
{
	int w = 4, h = 3, stride = 5;
	uint32_t front[5 * 3], back[5 * 3];
	for (int i = 0; i < 5 * 3; i++) {
		front[i] = m30c_px(9, 9, 9, 255);
		back[i] = m30c_px((uint8_t)i, 0, 0, 255);
	}
	/* a layer at the edge is clipped, not wrapped onto the next row */
	uint32_t layer[3 * 3];
	for (int i = 0; i < 9; i++) {
		layer[i] = m30c_px(0, 255, 0, 255);
	}
	uint32_t pad = back[1 * 5 + 4];
	uint64_t n = m30c_blit(back, w, h, stride, layer, 3, 3, 3, 3, 1, 3, 3, 1);
	CHECK(n == 1 * 2, "edge layer clipped to 1x2, wrote %llu", (unsigned long long)n);
	CHECK(back[1 * 5 + 3] == layer[0], "clipped layer at (3,1)");
	CHECK(back[1 * 5 + 4] == pad, "no wrap into padding");
	m30c_present(front, back, w, h, stride);
	CHECK(m30c_checksum(front, w, h, stride) == m30c_checksum(back, w, h, stride),
	    "presented buffer matches composed buffer");
}

static void
test_counters(void)
{
	m30c_stats_t s = { 0 };
	m30c_stats_present(&s, 1080, 2340, 1088, 1080);
	m30c_stats_layer(&s, 0xabc);
	m30c_stats_layer(&s, 0xdef);
	m30c_stats_rejected(&s);
	m30c_stats_complete(&s);
	CHECK(s.presents == 1 && s.completed == 1, "present accounting");
	CHECK(s.surfaces == 3, "surfaces = 2 layers + 1 rejected, got %llu",
	    (unsigned long long)s.surfaces);
	CHECK(s.layers == 2 && s.blits == 2, "layer/blit accounting");
	CHECK(s.rejected == 1, "rejected accounting");
	CHECK(s.checksum == (0xabc ^ 0xdef), "checksum XOR");
	CHECK(s.width == 1080 && s.dst_stride == 1080 && s.src_stride == 1088,
	    "latest geometry retained");
	s.presents = ~0ULL;
	m30c_stats_present(&s, 1, 2, 3, 4);
	CHECK(s.presents == 0, "unsigned 64-bit counters wrap defined-ly");
}

int
main(void)
{
	test_pixel_output();
	test_blending();
	test_clipping();
	test_stride_and_multilayer();
	test_presentation_and_sync();
	test_format_edge_cases();
	test_overlapping_layers();
	test_transparent_overlay();
	test_clipped_presentation();
	test_counters();
	if (failures) {
		printf("%d CPU RENDER TEST(S) FAILED\n", failures);
		return 1;
	}
	printf("ALL M30 CPU RENDER TESTS PASS\n");
	return 0;
}
