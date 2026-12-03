#!/usr/bin/env python3
with open('osfmk/vm/pmap_cs.h', 'r') as f:
    content = f.read()

old = '#include <TrustCache/API.h>'
new = '''// #include <TrustCache/API.h> - not available on macOS 26+
#if __has_include(<TrustCache/API.h>)
#include <TrustCache/API.h>
#else
// TrustCache not available on macOS 26+ SDK
#define TRUSTCACHE_NOT_AVAILABLE 1
#endif'''
content = content.replace(old, new)

with open('osfmk/vm/pmap_cs.h', 'w') as f:
    f.write(content)
print("Fixed TrustCache includes in pmap_cs.h")