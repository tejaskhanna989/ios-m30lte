#!/usr/bin/env python3
import os

# Only create stub CoreEntitlements headers if they don't already exist
coreent_dir = 'EXTERNAL_HEADERS/CoreEntitlements/V2'
os.makedirs(coreent_dir, exist_ok=True)

api_path = os.path.join(coreent_dir, 'API.h')
kernel_path = os.path.join(coreent_dir, 'Kernel.h')
priv_path = 'EXTERNAL_HEADERS/CoreEntitlements/CoreEntitlementsPriv.h'

# Only create stubs if they don't already exist
if not os.path.exists(api_path):
    api_h = '''#ifndef __CORE_ENTITLEMENTS_V2_API_H__
#define __CORE_ENTITLEMENTS_V2_API_H__

#include <sys/cdefs.h>
#include <stdint.h>
#include <stdbool.h>

__BEGIN_DECLS

// CoreEntitlements stub types for macOS 26+ compatibility
typedef int CEError_t;
typedef int CEQuery_t;
typedef void* CEQueryContext_t;
typedef void* CEKernelAPI_t;
typedef void* coreentitlements_t;

#define CEErrorNone 0
#define CEErrorInvalid -1
#define CEQueryTypeVersion 1

// Stub functions
static inline CEError_t CEQueryCreate(void** query) { return CEErrorInvalid; }
static inline void CEQueryRelease(void* query) {}
static inline CEError_t CEQueryExecute(void* query, void* result) { return CEErrorInvalid; }

__END_DECLS
#endif /* __CORE_ENTITLEMENTS_V2_API_H__ */
'''
    with open(api_path, 'w') as f:
        f.write(api_h)
    print("Created stub CoreEntitlements/V2/API.h")
else:
    print("CoreEntitlements/V2/API.h already exists, skipping")

if not os.path.exists(kernel_path):
    kernel_h = '''#ifndef __CORE_ENTITLEMENTS_V2_KERNEL_H__
#define __CORE_ENTITLEMENTS_V2_KERNEL_H__

#include <sys/cdefs.h>
#include <stdint.h>
#include <stdbool.h>

__BEGIN_DECLS

// CoreEntitlements kernel stub types
typedef int CEError_t;
typedef int CEQuery_t;
typedef void* CEQueryContext_t;
typedef void* CEKernelAPI_t;
typedef void* coreentitlements_t;

#define CEErrorNone 0
#define CEErrorInvalid -1

// Stub kernel functions
static inline CEError_t CEKernelQuery(void* ctx, void* result) { return -1; }

__END_DECLS
#endif /* __CORE_ENTITLEMENTS_V2_KERNEL_H__ */
'''
    with open(kernel_path, 'w') as f:
        f.write(kernel_h)
    print("Created stub CoreEntitlements/V2/Kernel.h")
else:
    print("CoreEntitlements/V2/Kernel.h already exists, skipping")

priv_dir = 'EXTERNAL_HEADERS/CoreEntitlements'
os.makedirs(priv_dir, exist_ok=True)
priv_path = os.path.join(priv_dir, 'CoreEntitlementsPriv.h')

if not os.path.exists(priv_path):
    priv_h = '''#ifndef __CORE_ENTITLEMENTS_PRIV_H__
#define __CORE_ENTITLEMENTS_PRIV_H__

#include <sys/cdefs.h>
#include <stdint.h>
#include <stdbool.h>

__BEGIN_DECLS

// CoreEntitlements private stub types
typedef struct coreentitlements_t coreentitlements_t;

__END_DECLS
#endif /* __CORE_ENTITLEMENTS_PRIV_H__ */
'''
    with open(priv_path, 'w') as f:
        f.write(priv_h)
    print("Created stub CoreEntitlements/CoreEntitlementsPriv.h")
else:
    print("CoreEntitlements/CoreEntitlementsPriv.h already exists, skipping")

print("CoreEntitlements stub creation complete")