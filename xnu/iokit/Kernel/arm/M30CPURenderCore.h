/*
 * M30 CPU renderer core.
 *
 * Pure, dependency-free pixel operations shared by the kernel presentation
 * path and host tests: clipped layer blits with source-over blending,
 * back-to-front buffer synchronization and a content checksum.
 *
 * Pixel format is 32-bit BGRA in memory order B,G,R,A (little endian), which
 * is what IOMobileFramebuffer scans out on this panel (4 bytes per pixel).
 * No locking, no allocation, no IOKit: the caller owns both buffers.
 */
#ifndef _M30_CPU_RENDER_CORE_H
#define _M30_CPU_RENDER_CORE_H

#include <stdint.h>

static inline uint32_t
m30c_px(uint8_t b, uint8_t g, uint8_t r, uint8_t a)
{
	return (uint32_t)b | ((uint32_t)g << 8) | ((uint32_t)r << 16) |
	       ((uint32_t)a << 24);
}

static inline uint8_t m30c_alpha(uint32_t p)
{
	return (uint8_t)(p >> 24);
}

/* Source-over: out = src + dst * (1 - src_a), per channel, rounded. */
static inline uint32_t
m30c_blend_px(uint32_t dst, uint32_t src)
{
	uint32_t sa = src >> 24;
	uint32_t out = 0;

	if (sa == 0) {
		return dst;
	}
	if (sa == 0xff) {
		return src;
	}
	uint32_t da = dst >> 24;
	uint32_t inv = 255 - sa;
	uint32_t oa = sa + (da * inv + 127) / 255;
	if (oa == 0) {
		return 0;
	}
	/* Non-premultiplied source-over: C = (Cs*As + Cd*Ad*(1-As)) / Ao. */
	uint32_t dterm = (da * inv + 127) / 255;
	for (int shift = 0; shift < 24; shift += 8) {
		uint32_t sc = (src >> shift) & 0xff;
		uint32_t dc = (dst >> shift) & 0xff;
		uint32_t c = (sc * sa + dc * dterm + oa / 2) / oa;
		out |= (c & 0xff) << shift;
	}
	out |= (oa & 0xff) << 24;
	return out;
}

/*
 * Copy a rectangle of src into dst with clipping against both surfaces.
 * dx/dy are the destination origin; w/h the requested size. Returns the
 * number of pixels written. When blend is false the pixels are copied as
 * is (including alpha); when true they are composited source-over.
 */
static inline uint64_t
m30c_blit(uint32_t *dst, int dst_w, int dst_h, int64_t dst_stride,
    const uint32_t *src, int src_w, int src_h, int64_t src_stride,
    int64_t dx, int64_t dy, int64_t w, int64_t h, int blend)
{
	int64_t sx = 0, sy = 0;
	uint64_t written = 0;

	if (w <= 0 || h <= 0) {
		return 0;
	}
	if (dx < 0) { sx = -dx; w += dx; dx = 0; }
	if (dy < 0) { sy = -dy; h += dy; dy = 0; }
	if (sx + w > src_w) { w = src_w - sx; }
	if (sy + h > src_h) { h = src_h - sy; }
	if (dx + w > dst_w) { w = dst_w - dx; }
	if (dy + h > dst_h) { h = dst_h - dy; }
	if (w <= 0 || h <= 0) {
		return 0;
	}
	for (int64_t y = 0; y < h; y++) {
		uint32_t *d = dst + (dy + y) * dst_stride + dx;
		const uint32_t *s = src + (sy + y) * src_stride + sx;
		if (!blend) {
			for (int64_t x = 0; x < w; x++) {
				d[x] = s[x];
			}
		} else {
			for (int64_t x = 0; x < w; x++) {
				d[x] = m30c_blend_px(d[x], s[x]);
			}
		}
		written += (uint64_t)w;
	}
	return written;
}

/*
 * Presentation: synchronize the back buffer into the scanned-out front
 * buffer. Both must have the same geometry and stride. Returns bytes copied.
 */
static inline uint64_t
m30c_present(uint32_t *front, const uint32_t *back, int w, int h,
    int64_t stride)
{
	uint64_t bytes = 0;

	for (int y = 0; y < h; y++) {
		for (int x = 0; x < w; x++) {
			front[y * stride + x] = back[y * stride + x];
		}
		bytes += (uint64_t)w * 4;
	}
	return bytes;
}

/* FNV-1a over the pixels of a rectangle: proves what was presented. */
static inline uint64_t
m30c_checksum(const uint32_t *buf, int w, int h, int64_t stride)
{
	uint64_t hash = 1469598103934665603ULL;

	for (int y = 0; y < h; y++) {
		for (int x = 0; x < w; x++) {
			uint32_t p = buf[y * stride + x];
			for (int i = 0; i < 4; i++) {
				hash ^= (p >> (i * 8)) & 0xff;
				hash *= 1099511628211ULL;
			}
		}
	}
	return hash;
}


/*
 * Cumulative presentation accounting. Counters are unsigned 64-bit and wrap
 * defined-ly; the retained geometry/stride/checksum describe the latest event.
 */
typedef struct {
	uint64_t presents;      /* present() entries */
	uint64_t surfaces;      /* surfaces received */
	uint64_t rejected;      /* invalid surfaces / unsupported format */
	uint64_t blits;         /* m30c_blit calls */
	uint64_t layers;        /* layers actually composited */
	uint64_t completed;     /* presentations finished */
	uint32_t width, height; /* latest destination geometry */
	uint32_t src_stride;    /* latest source stride, pixels */
	uint32_t dst_stride;    /* latest destination stride, pixels */
	uint64_t checksum;      /* XOR of composited layer checksums */
} m30c_stats_t;

static inline void
m30c_stats_present(m30c_stats_t *st, int w, int h, int src_stride,
    int dst_stride)
{
	st->presents++;
	st->width = (uint32_t)w;
	st->height = (uint32_t)h;
	st->src_stride = (uint32_t)src_stride;
	st->dst_stride = (uint32_t)dst_stride;
}

static inline void
m30c_stats_rejected(m30c_stats_t *st)
{
	st->surfaces++;
	st->rejected++;
}

static inline void
m30c_stats_layer(m30c_stats_t *st, uint64_t checksum)
{
	st->surfaces++;
	st->blits++;
	st->layers++;
	st->checksum ^= checksum;
}

static inline void
m30c_stats_complete(m30c_stats_t *st)
{
	st->completed++;
}

#endif /* _M30_CPU_RENDER_CORE_H */
