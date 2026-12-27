#!/usr/bin/env python3
import pathlib, re

ROOT = pathlib.Path(__file__).resolve().parents[1]
src = (ROOT / 'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch = (ROOT / 'xnu/patches-minimal/0457-m30-fb-noconsole-once.patch').read_text()

# Parse boot-arg once in start(), not in present().
assert 'static bool sweet_fb_mute_console;' in src
assert 'sweet_fb_mute_console = true;' in src
assert 'if (sweet_fb_mute_console) {' in src

# The parser call must not appear inside present().
m = re.search(r'AppleCLCD::present\(const uint8_t \*rec\)(.*?)(?=\n(?:bool|void|IOReturn|uint64_t)\nAppleCLCD::|\n}\n#endif)', src, re.S)
assert m, 'present() not found'
present = m.group(1)
assert 'PE_parse_boot_argn("sweetfb_noconsole"' not in present
assert 'PE_parse_boot_argn("a5fb_noconsole"' not in present
assert 'sweet_fb_mute_console' in present
assert 'fConsolePaused' in present

# start() must parse the boot arg.
m2 = re.search(r'bool\nAppleCLCD::start\(IOService \*provider\)(.*?)(?=\nvoid\nAppleCLCD::|\nuint64_t\nAppleCLCD::)', src, re.S)
assert m2, 'start() not found'
start = m2.group(1)
assert 'PE_parse_boot_argn("sweetfb_noconsole"' in start or 'PE_parse_boot_argn("a5fb_noconsole"' in start

# Patch carries the same fix.
assert '+static bool sweet_fb_mute_console;' in patch
assert '+\t\t\t\tsweet_fb_mute_console = true;' in patch or '+			sweet_fb_mute_console = true;' in patch
assert '-		if (PE_parse_boot_argn("sweetfb_noconsole"' in patch
assert '+		if (sweet_fb_mute_console) {' in patch

print('ok: noconsole boot-arg parsed once in start(), cached in present()')
