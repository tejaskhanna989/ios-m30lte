#!/usr/bin/env python3
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
patch = (ROOT / 'xnu/patches-minimal/0462-m30-uart-putc-bounded-timeout.patch').read_text()
p0457 = (ROOT / 'xnu/patches-minimal/0457-m30-fb-noconsole-once.patch').read_text()

# --- static patch checks (structure/intent, NOT hardware proof) ---
assert patch.startswith('--- a/pexpert/arm/pe_serial.c\n+++ b/pexpert/arm/pe_serial.c\n')
assert 'uart_putc_options_' in patch

# bounded safety timeout exists
for s in [
    'have_deadline',
    'nanoseconds_to_absolutetime(5000ULL * NSEC_PER_USEC, &interval);',
    'if (mach_absolute_time() >= deadline)',
    'goto next_fns;',
    'Drop this char',
    'Hibernation: no interrupt/timer wait path; do not spin.',
    'next_fns:',
    'fns->transmit_data((uint8_t)c);',
    'fns = fns->next;',
]:
    assert s in patch, s

# preserves existing ready->transmit path (transmit only after loop/ready)
assert 'while (!fns->transmit_ready()) {' in patch
assert patch.count('fns->transmit_data((uint8_t)c);') >= 1

# does not touch sweet_console_muted / start() console behavior
assert 'sweet_console_muted' not in patch
assert 'AppleCLCD::start' not in patch

# 0461 regression guard: 0457 must not set sweet_console_muted in start()
assert 'if (sweet_fb_mute_console)\n+\t\t\tsweet_console_muted = 1;' not in p0457
assert 'sweet_console_muted = 1;' in p0457  # present() path remains (0460 baseline)

# --- host logic harness (control-flow model only) ---
src = ROOT / 'tools/test_m30_uart_putc_timeout_harness.c'
with tempfile.TemporaryDirectory() as td:
    out = pathlib.Path(td) / 'h'
    subprocess.check_call(['gcc', '-Wall', '-Wextra', '-O2', '-o', str(out), str(src)])
    r = subprocess.run([str(out)], capture_output=True, text=True, check=True)
    assert r.stdout.strip() == 'ok'

print('ok (static patch checks + control-flow harness; no hardware proof)')
