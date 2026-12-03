#!/usr/bin/env python3
import re
with open('osfmk/arm64/proc_reg.h', 'r') as f:
    content = f.read()
pattern = r'(#elif defined \(M30LTE\) /\* Exynos 7904: Cortex-A73 \+ Cortex-A53 \*/\n\n/\* I-Cache \.\*/\n#define MMU_I_CLINE 6\n\n/\* D-Cache \.\*/\n#define MMU_CLINE   6\n\n)(?=#elif defined \(M30LTE\) /\* Exynos 7904: Cortex-A73 \+ Cortex-A53 \*/)'
content = re.sub(pattern, '', content, count=1)
with open('osfmk/arm64/proc_reg.h', 'w') as f:
    f.write(content)
print("Removed duplicate M30LTE block from proc_reg.h")