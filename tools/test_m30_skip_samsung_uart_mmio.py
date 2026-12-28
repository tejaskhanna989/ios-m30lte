#!/usr/bin/env python3
import pathlib, subprocess, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
patch = (ROOT / 'xnu/patches-minimal/0464-m30-skip-samsung-uart-mmio.patch').read_text()

assert '--- a/pexpert/arm/pe_serial.c' in patch
assert '+++ b/pexpert/arm/pe_serial.c' in patch
assert '#if defined(ARM64_BOARD_CONFIG_M30LTE)' in patch
assert 'register_serial_functions(&apple_serial_functions);' in patch
assert 'Skipping registration' in patch
assert '(void)0;' in patch
assert '#else' in patch
assert '#endif' in patch
assert 'transmit_ready' not in patch
assert 'sweet_console_muted' not in patch
assert 'AppleCLCD::start' not in patch

src = (ROOT / 'xnu/pexpert/arm/pe_serial.c').read_text()
assert 'register_serial_functions(&sweet_fbcon_serial_functions);' in src

src_c = ROOT / 'tools/test_m30_skip_samsung_uart_mmio_harness.c'
with tempfile.TemporaryDirectory() as td:
    out = pathlib.Path(td) / 'h'
    subprocess.check_call(['gcc', '-Wall', '-Wextra', '-O2', '-o', str(out), str(src_c)])
    r = subprocess.run([str(out)], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == 'ok'

print('ok (static patch check + registration-skip harness; no hardware proof)')
