#!/usr/bin/env python3
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
fb=(ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch=(ROOT/'xnu/patches-minimal/0471-m30-notification-register-fix.patch').read_text()
# registerNotificationPort must store type/refcon so notify can deliver
assert 'if (type < SWEET_FB_NOTIFY_TYPES)' in fb
assert 'fFunc[type] = refCon ? refCon : 1;' in fb
assert 'fRefcon[type] = refCon;' in fb
# notify must not require fFunc[type] alone when refcon/port registered
assert 'if (func == 0 && refcon == 0)' in fb
# no IOLog/locks added to presentEngine
a=fb.index('AppleCLCD::presentEngine'); b=fb.index('IOMobileFramebufferUserClient::initWithTask',a); f=fb[a:b]
assert 'IOLog(' not in f
# patch touches expected file
assert '--- a/iokit/Kernel/arm/SweetFramebuffer.cpp' in patch
print('ok')
