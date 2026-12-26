#!/usr/bin/env python3
import pathlib, struct
ROOT = pathlib.Path('/home/tejas/Projects/iOS-M30LTE')
src = (ROOT/'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()
patch = (ROOT/'xnu/patches-minimal/0456-m30-digital-out-mode-abi.patch').read_text()

# must NOT publish canvas-width/height as OSNumber (IOMFB getEDTProperty expects CFData)
for name in ('canvas-width','canvas-height'):
    assert f'setProperty("{name}", OSNumber' not in src, name
    assert f'setProperty(\\"{name}\\", OSNumber' not in patch, name

# must publish as OSData with 4-byte native value
for text,label in ((src,'src'),(patch,'patch')):
    assert 'OSData::withBytes(&cw, sizeof(cw))' in text, label
    assert 'OSData::withBytes(&ch, sizeof(ch))' in text, label
    assert 'sizeof(cw)' in text or 'sizeof(uint32_t)' in text

# encoding: native LE uint32 (matches CFDataGetBytes into uint32 on ARM64)
assert struct.pack('<I', 1170) == b'\x92\x04\x00\x00'
assert struct.pack('<I', 2532) == b'\xe4\x09\x00\x00'
# source uses uint32_t locals assigned from fLogicalW/fLogicalH
assert 'uint32_t cw = fLogicalW;' in src
assert 'uint32_t ch = fLogicalH;' in src

# release after setProperty
assert 'cwData->release();' in src
assert 'chData->release();' in src

print('ok: canvas-width/height published as 4-byte LE OSData (not OSNumber)')
