#!/usr/bin/env python3
import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
s=(ROOT/'xnu/pexpert/arm/pe_serial.c').read_text()
assert 'm30_stderr_objc_suppressed' in s
assert 'objc-dup suppressed' in s
# must still emit non-matching lines
assert 'm30_pmsg_emit(line, (uint32_t)n);' in s
# bounded summary, not per-line flood
assert 'm30_stderr_objc_suppressed % 256' in s
# detects "Class " and "implemented in both" patterns
assert "buf[i]=='C' && buf[i+1]=='l' && buf[i+2]=='a' && buf[i+3]=='s' && buf[i+4]=='s'" in s
assert "buf[i+3]=='i' && buf[i+4]=='m' && buf[i+5]=='p'" in s
print('ok')
