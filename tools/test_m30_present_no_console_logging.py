#!/usr/bin/env python3
import pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
patch=(ROOT/'xnu/patches-minimal/0466-m30-present-no-console-logging.patch').read_text()
fb=(ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
pe=(ROOT/'xnu/pexpert/arm/pe_serial.c').read_text()
# patch targets both files, removes 0465 flag
assert '--- a/pexpert/arm/pe_serial.c' in patch
assert '--- a/iokit/Kernel/arm/SweetFramebuffer.cpp' in patch
assert '-volatile uint32_t sweet_fb_present_active;' in patch
# present() slice in mirror: no console print calls
a=fb.index('AppleCLCD::presentEngine(const uint8_t *rec)')
b=fb.index('IOMobileFramebufferUserClient::initWithTask',a)
f=fb[a:b]
for bad in ['IOLog(','printf(','kprintf(','sweet_fb_present_active','present console-before','present console-after','present enter','present loop','present exit']:
    assert bad not in f, bad
# presentation ops intact
for good in ['sweet_surface_try_copy(id)','s->kernelAddress()','m30c_blit(dst,','s->release()','m30c_stats_complete(&sweet_fb_stats)','fConsolePaused = true','sweet_fb_present_stage = 1','sweet_fb_present_stage = 3']:
    assert good in f, good
# flag gone everywhere in fb copy + pe copy
assert 'sweet_fb_present_active' not in fb
assert 'sweet_fb_present_active' not in pe
# normal console still elsewhere (start/setup logging remains in fb outside present)
assert 'IOLog("SWEET FB: AppleCLCD' in fb or "IOLog(\"SWEET FB: %ux%u" in fb or fb.count('IOLog(')>5
print('ok')
