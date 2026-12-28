#!/usr/bin/env python3
import pathlib
p = (pathlib.Path(__file__).resolve().parents[1] / 'xnu/patches-minimal/0465-m30-present-fbcon-draw-bypass.patch').read_text()
added = '\n'.join(l for l in p.splitlines() if l.startswith('+') and not l.startswith('+++'))
assert '--- a/pexpert/arm/pe_serial.c' in p
assert '+++ b/iokit/Kernel/arm/SweetFramebuffer.cpp' in p
# flag defined and used
assert 'volatile uint32_t sweet_fb_present_active;' in added
assert 'extern volatile uint32_t sweet_fb_present_active;' in added
# pmsg capture remains before bypass
assert 'm30_console_char(c);' in p
assert 'if (sweet_fb_present_active) {' in added
# set/clear around present console window
assert 'sweet_fb_present_active = 1;' in added
assert 'sweet_fb_present_active = 0;' in added
# no locks / no global mute / no UART changes
for bad in ['IOLock', 'lck_', 'mutex', 'IOSleep', 'msleep', 'disableConsoleOutput', 'sweet_console_muted = 0', 'register_serial_functions']:
    assert bad not in added, bad
print('ok')
