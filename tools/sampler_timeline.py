#!/usr/bin/env python3
"""Summarize a multi-sample sweet sampler capture from decoded.txt.

Input lines look like (from bsd/dev/sweet_sample.c + osfmk/kern/exception.c):

  SMP --- timebase 125/3
  SMP --- sample 3 ticks 0x1234
  SMP lsd[98] slide 0x... mh 0x... ticks 0x...
  SMP lsd t2 pc 0x... lr 0x... sp 0x... bt 0x... 0x...

For every (process, thread) the tool prints the pc sequence across samples
and classifies each sample as idle/waiting/active from the leaf symbol (raw
address when no symbols are available). A thread whose pc repeats across
consecutive samples is flagged STUCK; a thread whose whole backtrace
repeats while its pc changes is flagged LOOPING. This distinguishes "slow
progress", "rescan loop" and "parked on one wait" without a debugger.
"""
import collections
import re
import sys

SAMPLE_RE = re.compile(r'SMP --- sample (\d+) ticks (0x[0-9a-f]+)')
PROC_RE = re.compile(r'SMP (\S+)\[(\d+)\] slide (0x[0-9a-f]+) mh (0x[0-9a-f]+)')
THREAD_RE = re.compile(
    r'SMP (\S+) t(\d+) pc (0x[0-9a-f]+) lr (0x[0-9a-f]+)(?: sp (0x[0-9a-f]+))? bt((?: 0x[0-9a-f]+)*)')

# Leaf-kernel routine -> coarse state. The pc points just past the trap.
WAIT_SYMBOLS = {
    'workq_kernreturn': 'idle',
    'ulock_wait': 'waiting',
    'mach_msg2_trap': 'waiting',
    'mach_msg_trap': 'waiting',
    'semaphore_wait_trap': 'waiting',
    'kevent_id': 'waiting',
    'psynch_cvwait': 'waiting',
    'psynch_mutexwait': 'waiting',
    'waitq_wait': 'waiting',
}


def leaf_name(addr, symbols=None):
    if symbols and addr in symbols:
        return symbols[addr]
    return f'0x{addr:x}'


def state_of(name):
    for key, state in WAIT_SYMBOLS.items():
        if key in name:
            return state
    return 'active'


def parse(lines, symbols=None):
    """Return {'samples': [(idx, ticks)], 'threads': {key: [entry, ...]}}."""
    samples = []
    threads = collections.defaultdict(list)
    for raw in lines:
        line = raw.rstrip('\n')
        m = SAMPLE_RE.search(line)
        if m:
            samples.append((int(m.group(1)), int(m.group(2), 16)))
            continue
        m = THREAD_RE.search(line)
        if not m:
            continue
        proc, tid, pc, lr, sp, bt = m.groups()
        pcs = [int(pc, 16)] + [int(x, 16) for x in bt.split()]
        name = leaf_name(pcs[0], symbols)
        threads[(proc, int(tid))].append(dict(
            sample=len(samples) - 1 if samples else 0,
            pc=pcs[0], chain=tuple(pcs), leaf=name, state=state_of(name)))
    return dict(samples=samples, threads=dict(threads))


def summarize(parsed):
    out = []
    if parsed['samples']:
        times = [t for _, t in parsed['samples']]
        out.append('samples: %d ticks: %s deltas: %s' % (
            len(times), [hex(t) for t in times],
            [hex(b - a) for a, b in zip(times, times[1:])]))
    for key in sorted(parsed['threads']):
        seq = parsed['threads'][key]
        states = [e['state'] for e in seq]
        flags = []
        if len(seq) >= 2 and all(e['pc'] == seq[0]['pc'] for e in seq):
            flags.append('STUCK')
        if len(seq) >= 3 and len({e['chain'] for e in seq}) == 1:
            flags.append('LOOPING')
        out.append('%s t%d: %s %s%s' % (
            key[0], key[1], '>'.join(states),
            ' '.join(e['leaf'] for e in seq),
            (' [' + ','.join(flags) + ']') if flags else ''))
    return '\n'.join(out)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else '-'
    lines = sys.stdin if path == '-' else open(path, errors='replace')
    print(summarize(parse(lines)))


if __name__ == '__main__':
    main()
