#!/usr/bin/env python3
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
patch=(ROOT/'xnu/patches-minimal/0469-m30-presentation-engine.patch').read_text()
fb=(ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
surf=(ROOT/'xnu/iokit/Kernel/arm/SweetSurface.cpp').read_text()
for f in ['--- a/iokit/Kernel/arm/SweetFramebuffer.cpp','--- a/iokit/Kernel/arm/SweetSurface.cpp','--- a/iokit/Kernel/arm/SweetSurface.h']:
    assert f in patch, f
a=fb.index('AppleCLCD::presentEngine'); b=fb.index('IOMobileFramebufferUserClient::initWithTask',a); f=fb[a:b]
assert 'IOLog(' not in f and 'sweet_surface_try_copy(id)' in f
assert 'sweet_surface_copy(id)' not in f
assert 'AppleCLCD::present(const uint8_t *rec)' in f and 'return presentEngine(rec);' in f
# receive/validate/acquire/transfer/complete markers
for stage in ['= 0;','= 4;','= 5;','= 6;','= 7;','= 8;','= 9;']:
    assert f'sweet_fb_present_stage {stage}' in f, stage
# validation + cleanup preserved
for good in ['s->memory == NULL','s->release()','m30c_blit(dst,','m30c_stats_complete(&sweet_fb_stats)']:
    assert good in f, good
# try-copy nonblocking
assert 'SweetSurface *\nsweet_surface_try_copy' in surf or 'sweet_surface_try_copy(uint32_t id)' in surf
assert 'IOLockTryLock(sweet_surface_lock)' in surf
# pixel core tests still present
assert (ROOT/'tools/test_m30_cpu_render.py').exists()
print('ok')
