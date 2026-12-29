#!/usr/bin/env python3
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
patch=(ROOT/'xnu/patches-minimal/0467-m30-present-stage-markers.patch').read_text()
fb=(ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
adds=[l for l in patch.splitlines() if l.startswith('+') and not l.startswith('+++')]
added='\n'.join(adds)
for bad in ['IOLog(','IOLock','IOSleep','IOMalloc','printf(']:
    assert bad not in added, bad
for n in [0,4,5,6,7,8,9]:
    assert f'sweet_fb_present_stage = {n};' in added, n
a=fb.index('AppleCLCD::presentEngine(const uint8_t *rec)'); b=fb.index('IOMobileFramebufferUserClient::initWithTask',a); f=fb[a:b]
assert 'IOLog(' not in f
order=[f.index(f'sweet_fb_present_stage = {n};') for n in [0,1,2,3,4,5,6,7,8,9]]
assert order==sorted(order)
assert f.index('sweet_fb_present_stage = 5;') < f.index('sweet_surface_try_copy(id);') < f.index('sweet_fb_present_stage = 6;')
assert f.index('sweet_fb_present_stage = 7;') < f.index('m30c_blit(dst,') < f.index('sweet_fb_present_stage = 8;')
assert f.index('sweet_fb_present_stage = 9;') < f.index('return copied;')
print('ok')
