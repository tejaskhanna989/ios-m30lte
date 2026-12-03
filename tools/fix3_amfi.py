#!/usr/bin/env python3
with open('libkern/libkern/amfi/amfi.h', 'r') as f:
    content = f.read()

old1 = '#include <CoreEntitlements/V2/API.h>\n#include <CoreEntitlements/V2/Kernel.h>'
new1 = '''// #include <CoreEntitlements/V2/API.h> - not available on macOS 26+
#ifndef __has_include
#define __has_include(x) 0
#endif
#if __has_include(<CoreEntitlements/V2/API.h>)
#include <CoreEntitlements/V2/API.h>
#include <CoreEntitlements/V2/Kernel.h>
#else
// CoreEntitlements not available on macOS 26+ SDK
#define KERN_AMFI_SUPPORTS_CORE_ENTITLEMENTS_V2 0
#define KERN_AMFI_SUPPORTS_OSENTITLEMENTS_API 0
#define KERN_AMFI_SUPPORTS_TRUST_CACHE_API 0
#define KERN_AMFI_SUPPORTS_MTE 0

// Stub type definitions for when CoreEntitlements is not available
#ifndef __CORE_ENTITLEMENTS_TYPES__
#define __CORE_ENTITLEMENTS_TYPES__
typedef int CEError_t;
typedef int CEQuery_t;
typedef void* CEQueryContext_t;
typedef void* CEKernelAPI_t;
typedef void* coreentitlements_t;
typedef int CEContext_t;
#define CEErrorNone 0
#define CEErrorInvalid -1
#define CEQueryTypeVersion 1
#define KERN_AMFI_SUPPORTS_CORE_ENTITLEMENTS_V2 0
#define KERN_AMFI_SUPPORTS_OSENTITLEMENTS_API 0
#define KERN_AMFI_SUPPORTS_TRUST_CACHE_API 0
#define KERN_AMFI_SUPPORTS_MTE 0
#endif // __CORE_ENTITLEMENTS_TYPES__
#endif'''
content = content.replace(old1, new1)

old2 = '#include <CoreEntitlements/CoreEntitlementsPriv.h>'
new2 = '''// #include <CoreEntitlements/CoreEntitlementsPriv.h> - not available on macOS 26+
#if __has_include(<CoreEntitlements/CoreEntitlementsPriv.h>)
#include <CoreEntitlements/CoreEntitlementsPriv.h>
#endif'''
content = content.replace(old2, new2)

with open('libkern/libkern/amfi/amfi.h', 'w') as f:
    f.write(content)
print("Fixed CoreEntitlements includes in amfi.h")