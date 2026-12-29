#!/usr/bin/env python3
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
fb=(ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch=(ROOT/'xnu/patches-minimal/0474-m30-present-content-evidence.patch').read_text()
assert 'm30_pe_emit("PE done"' in fb
assert 'm30_pe_emit("PE swap"' in fb
assert 'm30_pe_emit("PE notif"' in fb
assert 'sweet_pe_last_id' in fb
# no IOLog in presentEngine
a=fb.index('AppleCLCD::presentEngine'); b=fb.index('IOMobileFramebufferUserClient::initWithTask',a); f=fb[a:b]
assert 'IOLog(' not in f
# patch applies to SweetFramebuffer.cpp
assert '--- a/iokit/Kernel/arm/SweetFramebuffer.cpp' in patch
print('ok')
