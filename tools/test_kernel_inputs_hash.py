#!/usr/bin/env python3
"""Regressions for tools/kernel_inputs_hash.py."""
import kernel_inputs_hash as k


def test_hashes_are_stable_and_distinct():
    kh, ki = k.kernel_inputs()
    ph, pi = k.pack_inputs()
    assert kh == k.kernel_inputs()[0]
    assert ph == k.pack_inputs()[0]
    assert kh != ph
    assert ki['dxb_sha'] == k.DXB_SHA
    print('PASS: kernel and pack hashes are deterministic and distinct')


def test_kernel_covers_patches_pack_does_not():
    _, ki = k.kernel_inputs()
    _, pi = k.pack_inputs()
    assert any(p.startswith('xnu/patches-minimal/') for p in ki['files'])
    assert not any(p.startswith('xnu/') for p in pi['files'])
    assert pi['v68_boot_sha256'] == k.V68_BOOT_SHA256
    print('PASS: kernel hash covers XNU patches; pack hash covers only packaging')


def test_config_changes_kernel_hash():
    a = k.kernel_inputs()[0]
    b = k.kernel_inputs(machine_config='A5XELTE')[0]
    assert a != b
    print('PASS: configuration is part of the kernel hash')


if __name__ == '__main__':
    test_hashes_are_stable_and_distinct()
    test_kernel_covers_patches_pack_does_not()
    test_config_changes_kernel_hash()
