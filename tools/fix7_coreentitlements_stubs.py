#!/usr/bin/env python3
import os

# Create stub CoreEntitlements headers
coreent_dir = 'EXTERNAL_HEADERS/CoreEntitlements/V2'
os.makedirs(coreent_dir, exist_ok=True)

# API.h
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
with open(os.path.join(coreent_dir, 'API.h'), 'w') as f:
    f.write(api_h)

# Kernel.h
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
with open(os.path.join(coreent_dir, 'Kernel.h'), 'w') as f:
    f.write(kernel_h)

# CoreEntitlementsPriv.h
priv_dir = 'EXTERNAL_HEADERS/CoreEntitlements'
os.makedirs(priv_dir, exist_ok=True)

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
with open(os.path.join(priv_dir, 'CoreEntitlementsPriv.h'), 'w') as f:
    f.write(priv_h)

print("Created stub CoreEntitlements headers")