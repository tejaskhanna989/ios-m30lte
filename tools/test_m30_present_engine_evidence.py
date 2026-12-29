#!/usr/bin/env python3
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
fb=(ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch=(ROOT/'xnu/patches-minimal/0470-m30-present-engine-evidence.patch').read_text()
for name in ['sweet_pe_enter','sweet_pe_done','sweet_pe_last_copied','sweet_pe_null','sweet_swap_do_present','sweet_swap_present_ret']:
    assert name in fb, name
# incremented in presentEngine only (no IOLog)
a=fb.index('AppleCLCD::presentEngine'); b=fb.index('IOMobileFramebufferUserClient::initWithTask',a); f=fb[a:b]
assert 'sweet_pe_enter++;' in f
assert 'sweet_pe_done++;' in f
assert 'IOLog(' not in f
# watchdog emits evidence
assert 'SWEET PE #' in fb
assert 'sweet_swap_do_present' in fb
# trace emits evidence
assert 'pe enter %u done %u' in fb
assert '--- a/iokit/Kernel/arm/SweetFramebuffer.cpp' in patch
print('ok')
