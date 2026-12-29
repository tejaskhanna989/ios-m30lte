#!/usr/bin/env python3
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
src = (ROOT / 'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch = (ROOT / 'xnu/patches-minimal/0458-m30-fb-present-stage-breadcrumb.patch').read_text()
assert 'static volatile uint32_t sweet_fb_present_stage;' in src
a=src.index('AppleCLCD::presentEngine(const uint8_t *rec)')
b=src.index('IOMobileFramebufferUserClient::initWithTask',a)
f=src[a:b]
s1=f.index('sweet_fb_present_stage = 1;'); s2=f.index('sweet_fb_present_stage = 2;'); s3=f.index('sweet_fb_present_stage = 3;')
assert s1 < s2 < s3
assert 'IOLog(' not in f
window=f[s1:s3]
for bad in ('IOLockLock','IOLockUnlock','IOSleep','IOMalloc','thread_call','PE_parse_boot_argn'):
    assert bad not in window
assert '+static volatile uint32_t sweet_fb_present_stage;' in patch
assert '+IOLog("SWEET FB: trace #%llu present_stage %u mute %u\\n",' in patch or 'present_stage %u mute %u' in patch
print('ok: present() stage breadcrumbs present, no console logging in present()')
