#!/usr/bin/env python3
import re

with open('pexpert/arm/pe_serial.c', 'r') as f:
    content = f.read()

# Fix 1: Comment out the problematic MAC_CHECK_CALL macro definition
old_macro = '#define MAC_CHECK_CALL(check, mpc) DTRACE_MACF3(mac__call__ ## check, void *,'
new_macro = '// #define MAC_CHECK_CALL(check, mpc) DTRACE_MACF3(mac__call__ ## check, void *, - removed for clang 16+'
content = content.replace(old_macro, new_macro)

# Fix 2: Replace all MAC_CHECK_CALL macro usages with empty/no-op
# Pattern: MAC_CHECK_CALL(name, arg)
content = re.sub(r'MAC_CHECK_CALL\(\w+\s*,\s*[^)]*\)', '/* MAC_CHECK_CALL removed */', content)

with open('pexpert/arm/pe_serial.c', 'w') as f:
    f.write(content)
print("Fixed DTrace MAC_CHECK_CALL macros in pe_serial.c")