#!/usr/bin/env python3
import pathlib
p = (pathlib.Path(__file__).resolve().parents[1] / 'xnu/patches-minimal/0463-m30-uart-checkpoint-diag.patch').read_text()
added = '\n'.join(l for l in p.splitlines() if l.startswith('+') and not l.startswith('+++'))
assert '--- a/pexpert/arm/pe_serial.c' in p
assert 'm30_ck_emit' in p
assert 'm30_ck_seq' in p
assert 'if (seq >= 128) return;' in p
assert "m30_pmsg_emit(buf, 17);" in p
for bad in ['IOLog', 'serial_putc', 'printf', 'kalloc', 'IOMalloc', 'lck_', 'mutex', 'IOSleep', 'msleep']:
    assert bad not in added, bad
for phase in ["m30_ck_emit('B'", "m30_ck_emit('A'", "m30_ck_emit('E'", "m30_ck_emit('e'", "m30_ck_emit('T'", "m30_ck_emit('t'", "m30_ck_emit('N'"]:
    assert phase in added, phase
bi = p.find("m30_ck_emit('B'"); ri = p.find('unsigned int ready = fns->transmit_ready();'); ai = p.find("m30_ck_emit('A'")
assert bi < ri < ai
ei = p.find("m30_ck_emit('E'"); wi = p.find('serial_wait_for_interrupt(fns);'); e2 = p.find("m30_ck_emit('e'")
assert ei < wi < e2
ti = p.find("m30_ck_emit('T'"); td = p.find('fns->transmit_data((uint8_t)c);'); t2 = p.find("m30_ck_emit('t'")
assert ti < td < t2
ni = p.find("m30_ck_emit('N'"); nn = p.find('fns = fns->next;')
assert ni < nn
assert 'apple_uart_registers' not in p
assert '5000ULL * NSEC_PER_USEC' in p
print('ok')
