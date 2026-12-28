#!/usr/bin/env python3
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
src = (ROOT / 'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch = (ROOT / 'xnu/patches-minimal/0458-m30-fb-present-stage-breadcrumb.patch').read_text()

# stage breadcrumb exists
assert 'static volatile uint32_t sweet_fb_present_stage;' in src
assert 'sweet_fb_present_stage = 1;' in src
assert 'sweet_fb_present_stage = 2;' in src
assert 'sweet_fb_present_stage = 3;' in src

# ordering: console-before -> stage1 -> mute block -> stage2 -> console-after -> stage3
cb = src.index('present console-before swapid=%u paused=%d')
s1 = src.index('sweet_fb_present_stage = 1;')
s2 = src.index('sweet_fb_present_stage = 2;')
ca = src.index('present console-after swapid=%u paused=%d')
s3 = src.index('sweet_fb_present_stage = 3;')
assert cb < s1 < s2 < ca < s3

# no IOLog added inside the suspected window (only the two existing console markers)
window = src[s1:s2]
assert 'IOLog(' not in window
assert 'IOLog' not in window

# no new locks/waits/allocs in window
for bad in ('IOLockLock', 'IOLockUnlock', 'IOSleep', 'IOMalloc', 'thread_call', 'PE_parse_boot_argn'):
    assert bad not in window

# patch carries the same breadcrumbs
assert '+static volatile uint32_t sweet_fb_present_stage;' in patch
assert '+\tsweet_fb_present_stage = 1;' in patch
assert '+\tsweet_fb_present_stage = 2;' in patch
assert '+\tsweet_fb_present_stage = 3;' in patch
assert '+\t\tIOLog("SWEET FB: trace #%llu present_stage %u mute %u\\n",' in patch

print('ok: present() stage breadcrumbs present, no IOLog/locks/waits/allocs in suspected window')
