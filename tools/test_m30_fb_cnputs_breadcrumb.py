#!/usr/bin/env python3
import pathlib
p = (pathlib.Path(__file__).resolve().parents[1] / 'xnu/patches-minimal/0460-m30-cnputs-breadcrumb.patch').read_text()
adds = [l for l in p.splitlines() if l.startswith('+') and not l.startswith('+++')]
added = '\n'.join(adds)
for s in ['sweet_cnputs_stage','sweet_cnputs_count','sweet_cnputs_stage = 1;','sweet_cnputs_stage = 2;','sweet_cnputs_stage = 3;','sweet_cnputs_stage = 4;','sweet_cnputs_stage = 5;','sweet_cnputs_stage = 6;','trace #%llu cnputs stage %u count %u']:
    assert s in p, s
# no IOLog/locks/waits/allocs in the _cnputs instrumentation (serial_console.c hunk)
serial_adds = []
in_serial = False
for l in p.splitlines():
    if l.startswith('--- a/osfmk/console/serial_console.c'):
        in_serial = True
    elif l.startswith('--- a/') and 'serial_console' not in l:
        in_serial = False
    if in_serial and l.startswith('+') and not l.startswith('+++'):
        serial_adds.append(l)
serial_added = '\n'.join(serial_adds)
for bad in ['IOLog(','IOLockLock','IOSleep','IOMalloc','printf(']:
    assert bad not in serial_added, bad
print('ok')
