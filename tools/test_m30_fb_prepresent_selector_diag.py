#!/usr/bin/env python3
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
p = (ROOT / 'xnu/patches-minimal/0459-m30-fb-prepresent-selector-diag.patch').read_text()
adds = [l for l in p.splitlines() if l.startswith('+') and not l.startswith('+++')]
added = '\n'.join(adds)

# fixed-size, bounded
assert 'sweet_fb_sel_log[16];' in added
assert 'if (seln < 16) {' in added
assert 'sweet_fb_sel_log_count = seln + 1;' in added

# entry record (no behavior change)
assert 'uint32_t seln = sweet_fb_sel_log_count;' in added
assert 'sweet_fb_sel_log[seln] = selector;' in added

# path counters
assert 'sweet_fb_sel_swapbegin++;' in added
assert 'sweet_fb_sel_swapend++;' in added
assert 'sweet_fb_sel_setmode23++;' in added
assert 'sweet_fb_sel_getmode64++;' in added

# compact build identity + selector/path evidence in trace
assert 'build 0459 seln' in added
assert 'paths sb %u se %u sm23 %u gm64 %u' in added

# no alloc/lock/wait/recursion/unbounded logging added
for bad in ['IOMalloc','IOSleep','IOLockLock','IOLockUnlock','thread_call_enter','while (', 'for (']:
    assert bad not in added, bad

# no selector arg/return/fb state mutation
assert 'ret = kIOReturn' not in added
assert 'args->scalarInput' not in added
assert 'args->structureOutput' not in added

print('ok: 0459 pre-present selector diag patch static checks pass')
