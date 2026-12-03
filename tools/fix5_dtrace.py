#!/usr/bin/env python3
import re

with open('pexpert/arm/pe_serial.c', 'r') as f:
    content = f.read()

# Fix 1: Add a #define to disable MAC_CHECK_CALL before any usage
# Insert after all #include statements
disable_macro = '\n// Disable MAC_CHECK_CALL for clang 16+ compatibility\n#define MAC_CHECK_CALL(check, mpc) ((void)0)\n'

# Find the last #include line to insert our disable macro after includes
lines = content.split('\n')
insert_idx = 0
for i, line in enumerate(lines):
    stripped = line.strip()
    if stripped.startswith('#include'):
        insert_idx = i + 1
    elif stripped == '' or stripped.startswith('//') or stripped.startswith('/*'):
        continue
    else:
        # First non-include, non-comment, non-empty line
        break

lines.insert(insert_idx, disable_macro.rstrip())
content = '\n'.join(lines)

# Fix 2: Remove the MAC_CHECK_CALL macro definition if present
content = re.sub(
    r'#define MAC_CHECK_CALL\(check, mpc\) DTRACE_MACF3\(mac__call__ ## check, void \*,',
    '// #define MAC_CHECK_CALL(check, mpc) DTRACE_MACF3(mac__call__ ## check, void *, - disabled for clang 16+',
    content
)

# Fix 3: Replace all MAC_CHECK_CALL macro usages with empty statements
# Pattern: MAC_CHECK_CALL(name, arg) ;
content = re.sub(r'MAC_CHECK_CALL\(\w+\s*,\s*[^)]*\)\s*;', '/* MAC_CHECK_CALL removed */;', content)

# Fix 4: Also handle MAC_CHECK_CALL without semicolon
content = re.sub(r'MAC_CHECK_CALL\(\w+\s*,\s*[^)]*\)', '/* MAC_CHECK_CALL removed */', content)

with open('pexpert/arm/pe_serial.c', 'w') as f:
    f.write(content)
print("Fixed DTrace MAC_CHECK_CALL macros in pe_serial.c")