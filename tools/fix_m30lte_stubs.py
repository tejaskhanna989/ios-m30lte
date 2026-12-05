#!/usr/bin/env python3
"""Fix includes in osfmk/arm64/m30lte_stubs.c for the iOS 26.5 XNU build."""
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
old = '#include <kern/kdp.h>\n#include <sys/kdp.h>'
new = '#include <kdp/kdp.h>\n#include <kdp/kdp_common.h>\n#include <machine/cpu_data.h>'
if old in text:
    text = text.replace(old, new)
    path.write_text(text)
    print("Fixed m30lte_stubs.c includes")
else:
    print("m30lte_stubs.c: include pattern already fixed or not found")
