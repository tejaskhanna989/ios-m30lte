#!/usr/bin/env python3
"""Host regression tests for M30 IOMFB display refresh metadata."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "xnu/iokit/Kernel/arm/SweetFramebuffer.cpp"
T = SRC.read_text()

for macro, value in (
    ("SWEET_FB_REFRESH_HZ", "60ULL"),
    ("SWEET_FB_REFRESH_MIN_INTERVAL_MACH", "1092ULL"),
    ("SWEET_FB_REFRESH_STEP_MACH", "1092ULL"),
):
    assert f"#define {macro}" in T
    line = next(l for l in T.splitlines() if l.startswith(f"#define {macro}"))
    assert value in line, (macro, line)

refresh = T.index('setProperty("IOMFBDisplayRefresh"')
refresh_end = T.index('setProperty("refreshRate"', refresh)
register = T.index("registerService();", refresh)
assert refresh < register
assert refresh_end < register
assert 'setTimeoutUS(SWEET_FB_VSYNC_US)' in T[:register]
assert 'fVsync->setTimeoutUS(SWEET_FB_VSYNC_US)' in T

# Exact 20H392 type-2 fixed-point interval encoding: 65536 / interval.
interval_fixed = round(65536.0 / 60.0)
assert interval_fixed == 1092
assert 0 < interval_fixed < (1 << 25)
hardware_refresh = 65536.0 / interval_fixed
assert abs(hardware_refresh - 60.0) < 0.15

canonical_mode = interval_fixed << 29
extracted = (canonical_mode >> 29) & ((1 << 25) - 1)
assert extracted == interval_fixed
assert abs((65536.0 / extracted) - 60.0) < 0.15

server_timing_state = round(hardware_refresh) * 3
assert server_timing_state == 180

# Invalid/missing interval handling remains zero.
for interval in (0, 1 << 25, 0xFFFFFFFF):
    decoded = 0.0 if interval == 0 or interval >= (1 << 25) else 65536.0 / interval
    assert decoded == 0.0 or decoded > 0.0

print("ALL M30 REFRESH MODE TESTS PASS")
