#!/usr/bin/env python3
"""
Apply all source-tree fixes needed before building XNU 12377.121.6 for M30LTE.
Single entry point avoids fragile heredocs in the GitHub Actions workflow.
"""
import sys
from pathlib import Path

SRC = Path(sys.argv[1])

# 1. Remove duplicate M30LTE block from proc_reg.h (patch 0004 adds two)
proc = SRC / "osfmk/arm64/proc_reg.h"
if not proc.exists():
    print(f"WARNING: {proc} not found (patches not applied?)")
    lines = []
else:
    lines = proc.read_text().splitlines(keepends=True)
idx = [i for i, l in enumerate(lines) if "#elif defined (M30LTE)" in l and "Exynos" in l]
if len(idx) == 2:
    del lines[idx[1]:idx[1] + 9]
    proc.write_text("".join(lines))
    print("Fixed duplicate M30LTE block in proc_reg.h")
else:
    print(f"proc_reg.h: expected 2 M30LTE blocks, found {len(idx)} (already fixed?)")

# 2. Fix m30lte_stubs.c includes
stubs = SRC / "osfmk/arm64/m30lte_stubs.c"
if not stubs.exists():
    print(f"WARNING: {stubs} not found (patches not applied?)")
    text = ""
else:
    text = stubs.read_text()
old = "#include <kern/kdp.h>\n#include <sys/kdp.h>"
new = "#include <kdp/kdp.h>\n#include <kdp/kdp_common.h>\n#include <machine/cpu_data.h>"
if old in text:
    stubs.write_text(text.replace(old, new))
    print("Fixed m30lte_stubs.c includes")
else:
    print("m30lte_stubs.c: include pattern already fixed or not found")

# 3. TrustCache stub header + conditional includes
tc_dir = SRC / "EXTERNAL_HEADERS/TrustCache"
tc_dir.mkdir(parents=True, exist_ok=True)
api = tc_dir / "API.h"
if not api.exists():
    api.write_text("""#ifndef __TRUSTCACHE_API_H__
#define __TRUSTCACHE_API_H__

#include <sys/cdefs.h>
#include <stdint.h>
#include <stdbool.h>
#include <mach/mach_types.h>

__BEGIN_DECLS

typedef struct trustcache_entry {
    uint8_t hash[32];
    uint32_t type;
    uint32_t flags;
} trustcache_entry_t;

typedef struct trustcache {
    uint32_t magic;
    uint32_t version;
    uint32_t entry_count;
    trustcache_entry_t entries[];
} trustcache_t;

#define TRUSTCACHE_MAGIC 0x74727573
#define TRUSTCACHE_VERSION 1

static inline int trustcache_verify_signature(const void* data, size_t len) {
    return 0;
}
static inline int trustcache_check_cdhash(const void* cdhash, const trustcache_t* tc) {
    return 0;
}
static inline const trustcache_t* trustcache_get_kernel_trustcache(void) {
    return NULL;
}

__END_DECLS
#endif /* __TRUSTCACHE_API_H__ */
""")
    print("Created stub TrustCache/API.h")
else:
    print("TrustCache/API.h already exists")

tc_old = "#include <TrustCache/API.h>"
tc_new = """// TrustCache/API.h is not in the iPhoneOS SDK; use a stub when unavailable.
#if __has_include(<TrustCache/API.h>)
#include <TrustCache/API.h>
#else
#define TRUSTCACHE_NOT_AVAILABLE 1
#endif"""
for rel in ("osfmk/vm/pmap_cs.h", "libkern/libkern/amfi/amfi.h"):
    p = SRC / rel
    if p.exists():
        t = p.read_text()
        if tc_old in t:
            p.write_text(t.replace(tc_old, tc_new))
            print(f"Fixed TrustCache include in {rel}")
        else:
            print(f"{rel}: TrustCache include already fixed or not found")

print("All source fixes complete")
