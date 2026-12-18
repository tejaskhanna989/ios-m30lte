#!/usr/bin/env python3
"""Regressions for tools/sampler_timeline.py."""
import sampler_timeline as st

CAPTURE = """\
SMP --- timebase 125/3
SMP --- sample 0 ticks 0x1000
SMP lsd[98] slide 0x18ac8000 mh 0x1008cc000 ticks 0x1000
SMP lsd t0 pc 0x1c26114f0 lr 0x1a661e454 sp 0x16f533650 bt 0x1a661ee00
SMP lsd t2 pc 0x181c30f28 lr 0x181ce5db8 sp 0x16f646b30 bt 0x181ce5db8
SMP --- sample 1 ticks 0x8000
SMP lsd[98] slide 0x18ac8000 mh 0x1008cc000 ticks 0x8000
SMP lsd t0 pc 0x1c26114f0 lr 0x1a661e454 sp 0x16f533650 bt 0x1a661ee00
SMP lsd t2 pc 0x181ce570c lr 0x181ce5db8 sp 0x16f646b30 bt 0x181ce5db8
SMP --- sample 2 ticks 0xf000
SMP lsd[98] slide 0x18ac8000 mh 0x1008cc000 ticks 0xf000
SMP lsd t0 pc 0x1c26114f0 lr 0x1a661e454 sp 0x16f533650 bt 0x1a661ee00
SMP lsd t2 pc 0x181ce570c lr 0x181ce5db8 sp 0x16f646b30 bt 0x181ce5db8
"""


def test_parse_groups_by_sample():
    p = st.parse(CAPTURE.splitlines(), symbols={0x1c26114f0: '___workq_kernreturn'})
    assert [i for i, _ in p['samples']] == [0, 1, 2]
    assert [t for _, t in p['samples']] == [0x1000, 0x8000, 0xf000]
    assert [e['sample'] for e in p['threads'][('lsd', 2)]] == [0, 1, 2]
    assert p['threads'][('lsd', 0)][0]['state'] == 'idle'
    assert p['threads'][('lsd', 2)][0]['state'] == 'active'
    print('PASS: samples grouped with ticks, threads keyed by process/thread')


def test_flags_stuck_and_looping():
    text = st.summarize(st.parse(CAPTURE.splitlines(),
                                 symbols={0x1c26114f0: '___workq_kernreturn'}))
    assert 't0: idle>idle>idle' in text and '[STUCK,LOOPING]' in text, text
    # t2 keeps the same caller chain but its pc moves: progress, not stuck.
    t2 = [l for l in text.splitlines() if ' t2:' in l][0]
    assert 'STUCK' not in t2, t2
    print('PASS: repeated pc flags STUCK/LOOPING, moving pc does not')


def test_symbol_map_classifies_waits():
    p = st.parse(CAPTURE.splitlines(),
                 symbols={0x181c30f28: 'XCFBundleCopyFolderURL'})
    assert p['threads'][('lsd', 2)][0]['leaf'] == 'XCFBundleCopyFolderURL'
    assert st.state_of('___ulock_wait') == 'waiting'
    assert st.state_of('mach_msg2_trap') == 'waiting'
    print('PASS: symbol map and wait classification')


if __name__ == '__main__':
    test_parse_groups_by_sample()
    test_flags_stuck_and_looping()
    test_symbol_map_classifies_waits()
