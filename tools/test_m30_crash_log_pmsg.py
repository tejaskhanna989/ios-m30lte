#!/usr/bin/env python3
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
patch = (ROOT / 'xnu/patches-minimal/0477-m30-crash-log-pmsg.patch').read_text()
assert '--- a/osfmk/kern/exception.c' in patch
assert '+++ b/osfmk/kern/exception.c' in patch
assert 'CEXC %s pid=%d sig=%d' in patch
assert 'CEXC %s pc=0x%llx' in patch
assert 'CEXC %.232s' in patch
assert 'm30_pmsg_emit((const uint8_t *)pbuf' in patch
# no behavior changes outside crash logging
assert 'SweetFramebuffer' not in patch
assert 'thread_block' not in patch
print('ok')
