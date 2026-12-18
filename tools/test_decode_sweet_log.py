#!/usr/bin/env python3
"""Regressions for tools/decode_sweet_log.py with a synthetic wrapped ring."""
import struct
import decode_sweet_log as d

SIZE = 4096


def region(total, ring):
    hdr = d.HEADER.pack(d.MAGICS[0], 1, SIZE, total, 7)
    return hdr.ljust(512, b'\0') + ring


def build(total):
    # Simulate a ring: bytes 0..total-1 written sequentially, keeping the last
    # SIZE bytes. Ring offset of byte n is n % SIZE.
    stream = b''.join(b'line %04d sample lsd t2 pc 0x1234\n' % i for i in range(total // 30 + 1))
    stream = stream[:total]
    ring = bytearray(SIZE)
    for n, ch in enumerate(stream):
        ring[n % SIZE] = ch
    return stream, region(total, bytes(ring))


def test_small_ring_not_wrapped():
    stream, reg = build(SIZE // 2)
    info = d.parse(reg)
    assert d.contents(info) == stream
    print('PASS: ring smaller than window returns exact stream')


def test_wrapped_ring_chronological():
    stream, reg = build(SIZE * 3 + 123)
    info = d.parse(reg)
    got = d.contents(info)
    assert got == stream[-SIZE:], (len(got), len(stream[-SIZE:]))
    lines = [l for l in d.text_lines(got) if 'pc 0x1234' in l]
    assert lines, 'no complete sample lines decoded'
    assert lines[-1].startswith('line')
    print('PASS: wrapped ring rotated to chronological order')


def test_bad_magic():
    try:
        d.parse(b'X' * 1024)
    except SystemExit as e:
        assert 'not a persistent log region' in str(e)
        print('PASS: bad magic rejected')
    else:
        raise AssertionError('bad magic accepted')


def test_a5xlog1_header():
    hdr = d.HEADER.pack(b'A5XLOG1\0', 1, SIZE, 100, 9)
    info = d.parse(hdr.ljust(512, b'\0') + bytes(SIZE))
    assert info['seq'] == 9 and info['size'] == SIZE
    print('PASS: A5XLOG1 (0110) header accepted')


if __name__ == '__main__':
    test_small_ring_not_wrapped()
    test_wrapped_ring_chronological()
    test_bad_magic()
    test_a5xlog1_header()
