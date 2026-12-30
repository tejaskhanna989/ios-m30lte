#!/usr/bin/env python3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
patch = (ROOT / 'xnu/patches-minimal/0476-m30-nemesis-exception-capture.patch').read_text()
fb = (ROOT / 'xnu/iokit/Kernel/arm/SweetFramebuffer.cpp').read_text()

# patch targets only exception/exit paths
assert '--- a/osfmk/kern/exception.c' in patch
assert '+++ b/osfmk/kern/exception.c' in patch
assert '--- a/bsd/kern/kern_exit.c' in patch
assert '+++ b/bsd/kern/kern_exit.c' in patch
assert 'SweetFramebuffer.cpp' not in patch

# SMP5 volume reduced substantially (0475 was < 8 / < 160)
assert 'sample_id <= 3 && pmsg_n < 2 && pmsg_budget < 16' in patch
old = 'pmsg_n < 8 && pmsg_budget < 160'
# old budget appears only as removed line
assert patch.count(old) == 1
assert f'-\t\t\tif (waiting && {old})' in patch or f'-			if (waiting && {old})' in patch

# direct crash evidence survives console mute (pmsg, not printf-only)
assert 'm30_pmsg_emit_cstr' in patch
assert 'CEXC %s pid=%d sig=%d' in patch
assert 'CEXC %s pc=0x%llx' in patch
assert 'CEXC %.232s' in patch
assert 'CEXC %s reason' in patch

# heap-scan reason emitted directly to pmsg
assert 'SEX scan %s' in patch
assert 'SEX %.*s' in patch
assert 'SEX done %s scanned=%lluKB strings=%d' in patch
assert 'sex_emit < 8' in patch
assert 'Terminating' in patch  # capture libc++abi/ObjC terminating strings

# exit reason emitted directly
assert 'CEXC %s ns=%u code=0x%llx' in patch
assert 'm30_pmsg_emit((const uint8_t *)pbuf' in patch

# no display/locking/scheduling/presentation behavior changes
for needle in ('swap(', 'presentEngine', 'IORecursiveLockLock', 'thread_block', 'setTimerDeadline', 'SweetFramebuffer'):
    assert needle not in patch

# SweetFramebuffer untouched
assert 'm30_pe_emit("PE swap"' in fb

print('ok')
