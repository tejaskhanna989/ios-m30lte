#ifndef __TRUSTCACHE_API_H__
#define __TRUSTCACHE_API_H__

#include <sys/cdefs.h>
#include <stdint.h>
#include <stdbool.h>

__BEGIN_DECLS

#define kUUIDSize        16
#define kTCEntryHashSize 32

typedef struct _TCReturn { uint8_t component; uint8_t error; uint32_t uniqueError; } TCReturn_t;
#define kTCReturnSuccess 0
#define kTCReturnError 1
#define kTCReturnDuplicate 2
#define kTCReturnNotFound 3

typedef uint32_t TCType_t;
#define kTCTypeInvalid 0
#define kTCTypeLTRS 1
#define kTCTypeLegacy 2
#define kTCTypeStatic 3
#define kTCTypeDTRS 4
#define kTCTypeEngineering 5
#define kTCTypeCryptex1BootOS 6
#define kTCTypeCryptex1BootApp 7
#define kTCTypeTotal 8

typedef uint32_t TCQueryType_t;
#define kTCQueryTypeTotal 1

typedef uint32_t TCCapabilities_t;
#define kTCCapabilityNone 0

typedef struct _TCTypeConfig { const char *entitlementValue; } TCTypeConfig_t;
static inline TCTypeConfig_t TCTypeConfig_get(uint32_t idx) { (void)idx; return (TCTypeConfig_t){0}; }

typedef struct _TrustCacheRuntime { bool allowEngineeringTC; uint32_t _opaque[3]; } TrustCacheRuntime_t;
typedef struct _TrustCacheMutableRuntime { uint32_t _opaque[4]; } TrustCacheMutableRuntime_t;
typedef struct _TrustCache { uint32_t _opaque[4]; } TrustCache_t;
typedef struct _TrustCacheQueryToken { const TrustCache_t *trustCache; const void *trustCacheEntry; } TrustCacheQueryToken_t;

#define trustCacheInitializeRuntime(...) ((void)0)

static inline TCReturn_t trustcache_verify_signature(const void *data, size_t len) { (void)data; (void)len; return (TCReturn_t){.error = kTCReturnSuccess}; }
static inline TCReturn_t trustcache_check_cdhash(const uint8_t cdhash[32], const TrustCache_t *tc) { (void)cdhash; (void)tc; return (TCReturn_t){.error = kTCReturnSuccess}; }
static inline const TrustCache_t *trustcache_get_kernel_trustcache(void) { return NULL; }

typedef struct _TCReturn { uint8_t component; uint8_t error; uint32_t uniqueError; } TCReturn_t;
#define kTCReturnSuccess 0
#define kTCReturnError 1
#define kTCReturnDuplicate 2
#define kTCReturnNotFound 3

typedef uint32_t TCType_t;
#define kTCTypeInvalid 0
#define kTCTypeLTRS 1
#define kTCTypeLegacy 2
#define kTCTypeStatic 3
#define kTCTypeDTRS 4
#define kTCTypeEngineering 5
#define kTCTypeCryptex1BootOS 6
#define kTCTypeCryptex1BootApp 7
#define kTCTypeTotal 8

typedef uint32_t TCQueryType_t;
#define kTCQueryTypeTotal 1

typedef struct _TCCapabilities { uint32_t version; uint64_t flags; } TCCapabilities_t;
#define kTCCapabilityNone 0

typedef struct _TCTypeConfig { const char *entitlementValue; } TCTypeConfig_t;
static inline TCTypeConfig_t TCTypeConfig_get(uint32_t idx) { (void)idx; return (TCTypeConfig_t){0}; }

typedef struct _TrustCacheRuntime { bool allowEngineeringTC; uint32_t _opaque[3]; } TrustCacheRuntime_t;
typedef struct _TrustCacheMutableRuntime { uint32_t _opaque[4]; } TrustCacheMutableRuntime_t;
typedef struct _TrustCache { uint32_t _opaque[4]; } TrustCache_t;
typedef struct _TrustCacheQueryToken { const TrustCache_t *trustCache; const void *trustCacheEntry; } TrustCacheQueryToken_t;

#define trustCacheInitializeRuntime(...) ((void)0)

static inline TCReturn_t trustcache_verify_signature(const void *data, size_t len) { (void)data; (void)len; return (TCReturn_t){.error = kTCReturnSuccess}; }
static inline TCReturn_t trustcache_check_cdhash(const uint8_t cdhash[32], const TrustCache_t *tc) { (void)cdhash; (void)tc; return (TCReturn_t){.error = kTCReturnSuccess}; }
static inline const TrustCache_t *trustcache_get_kernel_trustcache(void) { return NULL; }

/* TCReturn_t */
typedef struct _TCReturn { uint8_t component; uint8_t error; uint32_t uniqueError; } TCReturn_t;
#define kTCReturnSuccess 0
#define kTCReturnError 1
#define kTCReturnDuplicate 2
#define kTCReturnNotFound 3

/* TCType_t */
typedef uint32_t TCType_t;
#define kTCTypeInvalid 0
#define kTCTypeLTRS 1
#define kTCTypeLegacy 2
#define kTCTypeStatic 3
#define kTCTypeDTRS 4
#define kTCTypeEngineering 5
#define kTCTypeCryptex1BootOS 6
#define kTCTypeCryptex1BootApp 7
#define kTCTypeTotal 8

typedef uint32_t TCQueryType_t;
#define kTCQueryTypeTotal 1

typedef struct _TCCapabilities { uint32_t version; uint64_t flags; } TCCapabilities_t;
#define kTCCapabilityNone 0

typedef struct _TCTypeConfig { const char *entitlementValue; } TCTypeConfig_t;
static inline TCTypeConfig_t TCTypeConfig_get(uint32_t idx) { (void)idx; return (TCTypeConfig_t){0}; }

typedef struct _TrustCacheRuntime { bool allowEngineeringTC; uint32_t _opaque[3]; } TrustCacheRuntime_t;
typedef struct _TrustCacheMutableRuntime { uint32_t _opaque[4]; } TrustCacheMutableRuntime_t;
typedef struct _TrustCache { uint32_t _opaque[4]; } TrustCache_t;
typedef struct _TrustCacheQueryToken { const TrustCache_t *trustCache; const void *trustCacheEntry; } TrustCacheQueryToken_t;

#define trustCacheInitializeRuntime(...) ((void)0)

static inline TCReturn_t trustcache_verify_signature(const void *data, size_t len) { (void)data; (void)len; return (TCReturn_t){.error = kTCReturnSuccess}; }
static inline TCReturn_t trustcache_check_cdhash(const uint8_t cdhash[32], const TrustCache_t *tc) { (void)cdhash; (void)tc; return (TCReturn_t){.error = kTCReturnSuccess}; }
static inline const TrustCache_t *trustcache_get_kernel_trustcache(void) { return NULL; }

__END_DECLS
#endif /* __TRUSTCACHE_API_H__ */
