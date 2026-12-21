#!/usr/bin/env python3
"""Repack an M30 BOOT image on the accepted v68 baseline.

The v68 BOOT (sha256 629843b5...) is the rollback baseline. This tool keeps
its shim slot, ADT, boot header fields and payload cmdline byte-identical
and replaces only the XNU kernel inside the payload. The header's
kernel_size field changes when the payload size changes; its stale v68
image id is preserved verbatim (it is identical in shim-boot.img and
ios-boot.img although their kernel blobs differ, so it carries no
integrity meaning).

  pack_boot.py --baseline ios-boot.img --kernel K --out NEW.img
  pack_boot.py --baseline ios-boot.img --kernel V68_K --self-test

--adt defaults to the ADT embedded in the baseline payload, so the accepted
image's own boot data is reused rather than a possibly different archived
input. --self-test rebuilds from the v68 kernel and requires the result to
equal the baseline byte for byte.
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mkpayload  # noqa: E402

BASELINE_SHA256 = '629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50'
MAGIC = b'ANDROID!'
SHIM_SIZE = 0x20000  # v68 shim slot: 5456-byte shim then zero padding
PAGE = 2048
CMDLINE_OFF = 0x48
CMDLINE_LEN = 608


def u32(b, off):
    return struct.unpack_from('<I', b, off)[0]


def header_fields(hdr):
    return dict(
        kernel_size=u32(hdr, 8), kernel_addr=u32(hdr, 12),
        ramdisk_size=u32(hdr, 16), ramdisk_addr=u32(hdr, 20),
        second_size=u32(hdr, 24), second_addr=u32(hdr, 28),
        tags_addr=u32(hdr, 32), page_size=u32(hdr, 36),
        header_version=u32(hdr, 40), os_version=u32(hdr, 44),
        board=hdr[48:64].split(b'\0')[0].decode(),
        cmdline=hdr[64:64 + 512].split(b'\0')[0].decode(),
        id=hdr[576:608].hex(),
    )


def payload_cmdline(payload):
    return payload[CMDLINE_OFF:CMDLINE_OFF + CMDLINE_LEN].split(b'\0')[0].decode()


def set_cmdline(base, overrides):
    """Replace key=value tokens in base by key, keeping order.

    Keys not present are appended in override order. Empty overrides return
    base unchanged, so the v68 self-test stays byte-identical.
    """
    tokens = base.split()
    for token in overrides.split():
        if '=' not in token:
            raise SystemExit(f'cmdline override {token!r} is not key=value')
        key = token.split('=', 1)[0]
        for i, existing in enumerate(tokens):
            if existing.split('=', 1)[0] == key:
                tokens[i] = token
                break
        else:
            tokens.append(token)
    return ' '.join(tokens)


def payload_adt(payload):
    adt_off, adt_size = struct.unpack_from('<QQ', payload, 0x20)
    if not adt_size or adt_off + adt_size > len(payload):
        raise SystemExit('baseline payload has no valid embedded ADT')
    return payload[adt_off:adt_off + adt_size]


def baseline_parts(baseline):
    data = Path(baseline).read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    if sha != BASELINE_SHA256:
        raise SystemExit(f'baseline sha256 {sha} != accepted v68 {BASELINE_SHA256}')
    hdr = data[:PAGE]
    if hdr[:8] != MAGIC:
        raise SystemExit('baseline header magic is not ANDROID!')
    f = header_fields(hdr)
    if f['ramdisk_size'] or f['second_size'] or f['header_version'] != 0:
        raise SystemExit(f'unexpected v68 layout: {f}')
    combined = data[PAGE:PAGE + f['kernel_size']]
    if len(combined) != f['kernel_size']:
        raise SystemExit('baseline truncated')
    shim_slot, payload = combined[:SHIM_SIZE], combined[SHIM_SIZE:]
    if payload[:8] != b'M30LTXNU':
        raise SystemExit('baseline payload magic is not M30LTXNU')
    if shim_slot[5456:] != b'\0' * (SHIM_SIZE - 5456):
        raise SystemExit('baseline shim slot has non-zero tail')
    return data, hdr, combined, shim_slot, payload, f


def build(baseline, kernel, adt=None, out=None, cmdline=None):
    data, hdr, combined, shim_slot, payload, f = baseline_parts(baseline)
    if adt is None:
        adt = payload_adt(payload)
    if cmdline is None:
        cmdline = payload_cmdline(payload)
    blob, info = mkpayload.build(kernel, adt, cmdline)
    new_combined = shim_slot + blob
    hdr2 = bytearray(hdr)  # everything except kernel_size stays v68-identical
    struct.pack_into('<I', hdr2, 8, len(new_combined))
    image = bytes(hdr2) + new_combined
    image += b'\0' * (-len(new_combined) % PAGE)
    if out:
        Path(out).write_bytes(image)
    return image, info, dict(
        cmdline=cmdline, adt_sha256=hashlib.sha256(adt).hexdigest(),
        header=header_fields(hdr2), baseline_sha256=BASELINE_SHA256,
        image_sha256=hashlib.sha256(image).hexdigest(),
        combined_sha256=hashlib.sha256(new_combined).hexdigest(),
        kernel_sha256=hashlib.sha256(Path(kernel).read_bytes()).hexdigest())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--baseline', required=True)
    ap.add_argument('--kernel', required=True)
    ap.add_argument('--adt', help='default: ADT embedded in the baseline payload')
    ap.add_argument('--append-cmdline', default='',
                    help='suffix appended to the baseline payload cmdline')
    ap.add_argument('--set-cmdline', default='',
                    help='space-separated key=value tokens that replace the '
                         'same key in the baseline payload cmdline')
    ap.add_argument('--self-test', action='store_true',
                    help='rebuild from the v68 kernel and require byte equality')
    ap.add_argument('--out')
    a = ap.parse_args()
    if a.self_test:
        # Regression test for the cmdline override helper: replace by key,
        # append unknown keys, and leave the v68 cmdline untouched when empty.
        cases = [
            ('a=1 b=2', '', 'a=1 b=2'),
            ('maxmem=292 a=1', 'maxmem=2048', 'maxmem=2048 a=1'),
            ('a=1', 'b=2 a=3', 'a=3 b=2'),
            ('a=1 b=2', 'maxmem=2048', 'a=1 b=2 maxmem=2048'),
        ]
        for base, over, want in cases:
            got = set_cmdline(base, over)
            if got != want:
                raise SystemExit(f'SELF-TEST FAILED: set_cmdline({base!r}, '
                                 f'{over!r}) = {got!r}, want {want!r}')
        image, info, meta = build(a.baseline, a.kernel, a.adt)
        expected = Path(a.baseline).read_bytes()
        if image != expected:
            raise SystemExit(f'SELF-TEST FAILED: rebuilt {len(image)} B != '
                             f'baseline {len(expected)} B or bytes differ')
        print('SELF-TEST PASS: v68 BOOT reproduced byte-identically')
        print('adt_sha256:', meta['adt_sha256'])
        print('cmdline:', meta['cmdline'])
        return
    if not a.out:
        raise SystemExit('need --out (or --self-test)')
    cmdline = payload_cmdline(baseline_parts(a.baseline)[4])
    if a.set_cmdline:
        cmdline = set_cmdline(cmdline, a.set_cmdline)
    if a.append_cmdline:
        cmdline = cmdline + ' ' + a.append_cmdline
    image, info, meta = build(a.baseline, a.kernel, a.adt, a.out,
                              cmdline if (a.set_cmdline or a.append_cmdline) else None)
    for k, v in info.items():
        if k != 'segs':
            print(f'{k}: {v}')
    for k, v in meta.items():
        print(f'{k}: {v}')


if __name__ == '__main__':
    main()
