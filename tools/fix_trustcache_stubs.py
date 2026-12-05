#!/usr/bin/env python3
import os
import sys

def main():
    src_root = sys.argv[1] if len(sys.argv) > 1 else '.'

    # Create stub TrustCache headers
    trustcache_dir = os.path.join(src_root, 'EXTERNAL_HEADERS', 'TrustCache')
    os.makedirs(trustcache_dir, exist_ok=True)
    api_path = os.path.join(trustcache_dir, 'API.h')
    if not os.path.exists(api_path):
        api_h = '''#ifndef __TRUSTCACHE_API_H__
#define __TRUSTCACHE_API_H__

#include <sys/cdefs.h>
#include <stdint.h>
#include <stdbool.h>
#include <mach/mach_types.h>

__BEGIN_DECLS

// TrustCache stub types for iOS/macOS compatibility
// These are minimal stubs to allow kernel compilation without the full TrustCache framework

typedef struct trustcache_entry {
    uint8_t hash[32];  // SHA-256 hash
    uint32_t type;     // Entry type
    uint32_t flags;    // Flags
} trustcache_entry_t;

typedef struct trustcache {
    uint32_t magic;
    uint32_t version;
    uint32_t entry_count;
    trustcache_entry_t entries[];
} trustcache_t;

#define TRUSTCACHE_MAGIC 0x74727573  // 'trus'
#define TRUSTCACHE_VERSION 1

// Stub functions - these are no-ops when TrustCache is not available
static inline int trustcache_verify_signature(const void* data, size_t len) {
    return 0;  // Success (stub)
}

static inline int trustcache_check_cdhash(const void* cdhash, const trustcache_t* tc) {
    return 0;  // Success (stub)
}

static inline const trustcache_t* trustcache_get_kernel_trustcache(void) {
    return NULL;  // Not available
}

__END_DECLS
#endif /* __TRUSTCACHE_API_H__ */
'''
        with open(api_path, 'w') as f:
            f.write(api_h)
        print("Created stub TrustCache/API.h")
    else:
        print("TrustCache/API.h already exists, skipping")

    # Fix pmap_cs.h
    pmap_cs_path = os.path.join(src_root, 'osfmk', 'vm', 'pmap_cs.h')
    if os.path.exists(pmap_cs_path):
        with open(pmap_cs_path, 'r') as f:
            content = f.read()
        old = '#include <TrustCache/API.h>'
        new = '''// #include <TrustCache/API.h> - not available on macOS 26+
#if __has_include(<TrustCache/API.h>)
#include <TrustCache/API.h>
#else
// TrustCache not available on macOS 26+ SDK
#define TRUSTCACHE_NOT_AVAILABLE 1
#endif'''
        if old in content:
            content = content.replace(old, new)
            with open(pmap_cs_path, 'w') as f:
                f.write(content)
            print("Fixed TrustCache includes in pmap_cs.h")
        else:
            print("pmap_cs.h: TrustCache include already fixed or not found")
    else:
        print(f"pmap_cs.h not found at {pmap_cs_path}")

    # Fix amfi.h
    amfi_path = os.path.join(src_root, 'libkern', 'libkern', 'amfi', 'amfi.h')
    if os.path.exists(amfi_path):
        with open(amfi_path, 'r') as f:
            content = f.read()
        old = '#include <TrustCache/API.h>'
        new = '''// #include <TrustCache/API.h> - not available on macOS 26+
#if __has_include(<TrustCache/API.h>)
#include <TrustCache/API.h>
#else
// TrustCache not available on macOS 26+ SDK
#define TRUSTCACHE_NOT_AVAILABLE 1
#endif'''
        if old in content:
            content = content.replace(old, new)
            with open(amfi_path, 'w') as f:
                f.write(content)
            print("Fixed TrustCache includes in amfi.h")
        else:
            print("amfi.h: TrustCache include already fixed or not found")
    else:
        print(f"amfi.h not found at {amfi_path}")

    print("TrustCache stub creation complete")

if __name__ == '__main__':
    main()