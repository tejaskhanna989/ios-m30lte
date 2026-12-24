#!/usr/bin/env python3
"""Content hashes that decide whether an M30 XNU kernel rebuild is needed.

kernel hash covers everything that changes the built kernel:
  - the pinned darwin-xnu-build source commit
  - every file under xnu/patches-minimal (sorted, content hashed)
  - the build-script and verification tools
  - macos_version / kernel_config / machine_config / xnu_target
  - the declared toolchain identity (xnu/toolchain-id.txt)

pack hash covers what only changes the BOOT packaging (never the kernel):
  - tools/pack_boot.py, tools/mkpayload.py, tools/adt.py
  - the accepted v68 baseline BOOT sha256

  kernel_inputs_hash.py [--json] [--kernel|--pack|--all]
"""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DXB_REPO = 'https://github.com/blacktop/darwin-xnu-build'
DXB_SHA = '663906528d1cd5ea8fde7de6f16de73db9511549'
V68_BOOT_SHA256 = '629843b597fd665b7de6b6578a1605455ef5786ae9e06101b591d13a80bf8c50'
KERNEL_PATHS = [
    'tools/patch_build_sh.py', 'tools/patch_build_sh_ios.py',
    'tools/verify_m30_buildtree.py', 'tools/verify_m30_kernel.py',
    'tools/test_m30_refresh_mode.py',
    'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp',
]
PACK_PATHS = ['tools/pack_boot.py', 'tools/mkpayload.py', 'tools/adt.py']


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tracked_files(pattern):
    out = subprocess.run(['git', 'ls-files', pattern], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return sorted(p for p in out.splitlines() if p)


def kernel_inputs(macos_version='13.5', kernel_config='DEVELOPMENT',
                  machine_config='M30LTE', xnu_target='iphoneos'):
    files = tracked_files('xnu/patches-minimal/*') + [p for p in KERNEL_PATHS if (ROOT / p).exists()]
    toolchain = (ROOT / 'xnu/toolchain-id.txt')
    inputs = {
        'dxb_repo': DXB_REPO, 'dxb_sha': DXB_SHA,
        'macos_version': macos_version, 'kernel_config': kernel_config,
        'machine_config': machine_config, 'xnu_target': xnu_target,
        'toolchain_id': toolchain.read_text().strip() if toolchain.exists() else 'undeclared',
        'files': {p: file_hash(ROOT / p) for p in files},
    }
    return digest(inputs), inputs


def pack_inputs():
    inputs = {
        'v68_boot_sha256': V68_BOOT_SHA256,
        'files': {p: file_hash(ROOT / p) for p in PACK_PATHS if (ROOT / p).exists()},
    }
    return digest(inputs), inputs


def digest(inputs):
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--kernel', action='store_true')
    ap.add_argument('--pack', action='store_true')
    a = ap.parse_args()
    kh, ki = kernel_inputs()
    ph, pi = pack_inputs()
    if a.json:
        print(json.dumps({'kernel_hash': kh, 'kernel_inputs': ki,
                          'pack_hash': ph, 'pack_inputs': pi}))
    elif a.kernel:
        print(kh)
    elif a.pack:
        print(ph)
    else:
        print(f'kernel {kh}\npack {ph}')


if __name__ == '__main__':
    main()
