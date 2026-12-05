#!/usr/bin/env python3
"""
Apply all source-tree fixes needed before building XNU 12377.121.6 for M30LTE.
Single entry point avoids fragile heredocs in the GitHub Actions workflow.
"""
import sys
from pathlib import Path

SRC = Path(sys.argv[1])

# 1. Remove duplicate M30LTE/EXYNOS block from proc_reg.h (patch 0004 adds two)
proc = SRC / "osfmk/arm64/proc_reg.h"
if not proc.exists():
    print(f"WARNING: {proc} not found (patches not applied?)")
    lines = []
else:
    lines = proc.read_text().splitlines(keepends=True)
# Look for either M30LTE or EXYNOS7904 blocks with Exynos reference
idx = [i for i, l in enumerate(lines) if ("#elif defined (M30LTE)" in l or "#elif defined (EXYNOS7904)" in l) and "Exynos" in l]
if len(idx) == 2:
    del lines[idx[1]:idx[1] + 9]
    proc.write_text("".join(lines))
    print("Fixed duplicate Exynos block in proc_reg.h")
elif len(idx) == 0:
    print("proc_reg.h: no duplicate Exynos blocks found (already fixed or different layout)")
else:
    print(f"proc_reg.h: expected 2 Exynos blocks, found {len(idx)} (already fixed?)")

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
    stub_src = Path(__file__).resolve().parent / "trustcache_api_stub.h"
    api.write_text(stub_src.read_text())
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

# 4. CodeSignature/Entitlements.h stub
# Apple's private CodeSignature framework header is in the macOS SDK's Kernel
# PrivateHeaders but absent from the iPhoneOS SDK. Both consumers in
# xnu-12377.121.6 (bsd/net/necp_client.c and bsd/kern/kern_exec.c) only include
# it and do not reference any of its declarations, so an empty stub is correct.
cs_dir = SRC / "EXTERNAL_HEADERS/CodeSignature"
cs_dir.mkdir(parents=True, exist_ok=True)
cs_h = cs_dir / "Entitlements.h"
if not cs_h.exists():
    cs_h.write_text("""#ifndef __CODESIGNATURE_ENTITLEMENTS_H__
#define __CODESIGNATURE_ENTITLEMENTS_H__

/*
 * Stub for Apple's private <CodeSignature/Entitlements.h>, which is not
 * present in the iPhoneOS SDK. Only these entitlement-name constants are
 * referenced by open-source XNU (bsd/net/necp_client.c, bsd/kern/kern_exec.c).
 */
#define kCSWebBrowserNetworkEntitlement  "com.apple.security.network.client"
#define kCSWebBrowserGPUEntitlement      "com.apple.security.cs.allow-unsigned-executable-memory"
#define kCSWebBrowserHostEntitlement     "com.apple.security.cs.allow-jit"
#define kCSWebBrowserWebContentEntitlement "com.apple.security.network.server"

#endif /* __CODESIGNATURE_ENTITLEMENTS_H__ */
""")
    print("Created stub CodeSignature/Entitlements.h")
else:
    print("CodeSignature/Entitlements.h already exists")

print("All source fixes complete")
