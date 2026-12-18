#!/usr/bin/env python3
"""
Switch darwin-xnu-build's XNU KERNEL compile to a genuine iOS target.

Target selection in xnu-8796.141.3 is driven ONLY by SDKROOT:
  SDKROOT=iphoneos -> PLATFORM=iPhoneOS (SDK platform path, MakeInc.cmd:144-151)
                   -> XNU_TARGET_OS_IOS + -miphoneos-version-min + -Wl,-ios_version_min
                   (MakeInc.def:91-93)

Scope (all narrowly scoped; no global SDK modification):
  1. XNU kernel make + JSONDB make: SDKROOT=iphoneos
  2. libfirehose_kernel (linked into kernel): -sdk iphoneos, ARCHS already arm64
     after patch_build_sh.py, so its LC_BUILD_VERSION platform matches the kernel.
  3. libfirehose xcconfig uses -nostdinc with a restricted HEADER_SEARCH_PATHS;
     the KDK-installed mach/arm/vm_types.h needs <Availability.h> from the SDK
     usr/include, which is not in that list. Append the macOS SDK usr/include
     path to HEADER_SEARCH_PATHS for this target only (a controlled compatibility
     include path; no SDK files modified or overwritten).

The KDK force-load in MakeInc.def applies only to T6000/T8101/VMAPPLE, not
M30LTE, so no iOS KDK is required.
"""
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()

# --- 0. FIRST: Full-line replacements that include both SDKROOT and KDKROOT changes ---
# These must be done BEFORE the simple SDKROOT replacements below

# Remove KDKROOT from JSONDB make - exact match from build.sh (before any modifications)
json_db_make = 'make SDKROOT=macosx TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" LOGCOLORS=y BUILD_WERROR=0 BUILD_LTO=0 BUILD_JSON_COMPILATION_DATABASE=1 SRCROOT="${SRCROOT}" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" KDKROOT="${KDKROOT}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}" || true'
assert text.count(json_db_make) == 1, 'JSON DB make line not found'
text = text.replace(json_db_make,
                    'make SDKROOT=iphoneos TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" LOGCOLORS=y BUILD_WERROR=0 BUILD_LTO=0 BUILD_JSON_COMPILATION_DATABASE=1 SRCROOT="${SRCROOT}" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}" || true')

# Remove KDKROOT from kernel make - exact match from build.sh
kernel_make = 'make install -j8 VERBOSE=YES "${CTF_TOOL_OVERRIDES[@]}" SDKROOT=macosx TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" CONCISE=0 LOGCOLORS=y BUILD_WERROR=0 BUILD_LTO=0 SRCROOT="${SRCROOT}" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" KDKROOT="${KDKROOT}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}"'
assert text.count(kernel_make) == 1, 'kernel make line not found'
text = text.replace(kernel_make,
                    'make install -j8 VERBOSE=YES "${CTF_TOOL_OVERRIDES[@]}" SDKROOT=iphoneos TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" CONCISE=0 LOGCOLORS=y BUILD_WERROR=0 BUILD_LTO=0 SRCROOT="${SRCROOT}" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}"')

# Remove KDKROOT from libkernel make - exact match from build.sh
libkernel_make = 'make install -j8 VERBOSE=YES "${CTF_TOOL_OVERRIDES[@]}" "${lib_make_args[@]}" SDKROOT=macosx TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" CONCISE=0 LOGCOLORS=y BUILD_WERROR=0 BUILD_LTO=0 SRCROOT="${SRCROOT}" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" KDKROOT="${KDKROOT}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}"'
assert text.count(libkernel_make) == 1, 'libkernel make line not uniquely found'
text = text.replace(libkernel_make,
                    'make install -j8 VERBOSE=YES "${CTF_TOOL_OVERRIDES[@]}" "${lib_make_args[@]}" SDKROOT=iphoneos TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" CONCISE=0 LOGCOLORS=y BUILD_WERROR=0 BUILD_LTO=0 SRCROOT="${SRCROOT}" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}"')

# Remove KDKROOT from installhdrs - exact match from build.sh
installhdrs = 'make installhdrs SDKROOT=macosx ARCH_CONFIGS="X86_64 ARM64" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" KDKROOT="${KDKROOT}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}"'
assert text.count(installhdrs) == 1, 'installhdrs line not found'
text = text.replace(installhdrs,
                    'make installhdrs SDKROOT=iphoneos ARCH_CONFIGS="X86_64 ARM64" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}" TIGHTBEAMC=${TIGHTBEAMC} RC_DARWIN_KERNEL_VERSION=${RC_DARWIN_KERNEL_VERSION} MEMORY_SIZE="${MEMORY_SIZE_OVERRIDE}" SYSCTL_HW_PHYSICALCPU="${PHYS_CPU_OVERRIDE}" SYSCTL_HW_LOGICALCPU="${LOGICAL_CPU_OVERRIDE}" KERNEL_BUILDS_IN_PARALLEL="${KERNEL_PARALLELISM_OVERRIDE:-1}"')

# Also need to update libfirehose xcodebuild to use iphoneos SDK
libfh = 'xcodebuild install -target libfirehose_kernel -sdk macosx'
assert text.count(libfh) == 1, 'libfirehose_kernel xcodebuild line not found'
text = text.replace(libfh,
                    'xcodebuild install -target libfirehose_kernel -sdk iphoneos')

# --- 3.0 Make stub EXTERNAL_HEADERS visible to the kernel build ---------------
# The TrustCache stub header lives in $(SRCROOT)/EXTERNAL_HEADERS. Extend the
# existing INCFLAGS_SDK sed's replacement to include that directory (rather
# than overriding INCFLAGS_SDK on the make command line, which would clobber
# the SDK header paths and break under `set -u`).
old_inc_sdk_sed = "\\1 -I$(FAKEROOT_DIR)/usr/local/include/kernel|"
new_inc_sdk_sed = "\\1 -I$(FAKEROOT_DIR)/usr/local/include/kernel -I$(SRCROOT)/EXTERNAL_HEADERS|"
assert text.count(old_inc_sdk_sed) == 1, 'existing INCFLAGS_SDK sed replacement not found'
text = text.replace(old_inc_sdk_sed, new_inc_sdk_sed)

# --- 1. Remove KDKROOT requirement from build.sh -------------------------
# The macOS KDK doesn't have iOS kernel symbols. We need to build without KDKROOT.
# Patch the build.sh to not require KDKROOT for kernel build.

# Patch 1: Remove KDKROOT check in build_xnu() for JSONDB build
json_db_kdk_check = '''            if [ ! -d "${KDKROOT}" ]; then
                error "KDKROOT not found: ${KDKROOT} - please install from the Developer Portal"
                exit 1
            fi
            ensure_hw_env_overrides
            SRCROOT="${WORK_DIR}/xnu"
            OBJROOT="${BUILD_DIR}/xnu-compiledb.obj"'''
assert text.count(json_db_kdk_check) == 1, 'JSON DB KDK check not found'
text = text.replace(json_db_kdk_check,
                    'ensure_hw_env_overrides\n            SRCROOT="${WORK_DIR}/xnu"\n            OBJROOT="${BUILD_DIR}/xnu-compiledb.obj"')

# Patch 2: Remove KDKROOT check in build_xnu() for regular kernel build
# Note: The original has TWO escaped quotes at the end: \"$MACHINE_CONFIG\""
kernel_kdk_check = '''else
            running "📦 Building XNU kernel TARGET_CONFIGS=\\"$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG\\""
            if [ ! -d "${KDKROOT}" ]; then
                error "KDKROOT not found: ${KDKROOT} - please install from the Developer Portal"
                exit 1
            fi
            ensure_hw_env_overrides
            SRCROOT="${WORK_DIR}/xnu"
            OBJROOT="${BUILD_DIR}/xnu.obj"'''
assert text.count(kernel_kdk_check) == 1, 'kernel KDK check not found'
text = text.replace(kernel_kdk_check,
                    'else\n            running "📦 Building XNU kernel TARGET_CONFIGS=\\"$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG\\""\n            ensure_hw_env_overrides\n            SRCROOT="${WORK_DIR}/xnu"\n            OBJROOT="${BUILD_DIR}/xnu.obj"')

# Patch 3: Remove KDKROOT check in libkernel build
libkernel_kdk_check = '''if [ ! -f "${lib_archive}" ]; then
        running "📦 Building XNU library libkernel.${KERNEL_TYPE}.a"
        if [ ! -d "${KDKROOT}" ]; then
            error "KDKROOT not found: ${KDKROOT} - please install from the Developer Portal"
            exit 1
        fi
        SRCROOT="${WORK_DIR}/xnu"'''
assert text.count(libkernel_kdk_check) == 1, 'libkernel KDK check not found'
text = text.replace(libkernel_kdk_check,
                    'if [ ! -f "${lib_archive}" ]; then\n        running "📦 Building XNU library libkernel.${KERNEL_TYPE}.a"\n        SRCROOT="${WORK_DIR}/xnu"')

# --- 2. Other xcodebuild invocations with -sdk macosx -------------------------
# These are HOST tools (mig, ctf, libsyscall, bootstrap, kmod) - keep using macOS SDK
# We explicitly DO NOT patch these to iphoneos

# mig.xcodeproj - this is a HOST tool (runs on macOS), keep using macOS SDK
# ctf tools - these are HOST tools, keep using macOS SDK
# xcodebuild installhdrs for bootstrap and kmod - HOST tools, keep macosx
# libsyscall installhdrs - HOST tool (generates headers), keep macosx

# libsyscall installhdrs - this is a HOST tool (generates headers), keep macosx
libsyscall_installhdrs = 'xcodebuild installhdrs -sdk macosx TARGET_CONFIGS="$KERNEL_CONFIG $ARCH_CONFIG $MACHINE_CONFIG" ARCHS="arm64 arm64e" VALID_ARCHS="arm64 arm64e" OBJROOT="${OBJROOT}" SYMROOT="${SYMROOT}" DSTROOT="${DSTROOT}" FAKEROOT_DIR="${FAKEROOT_DIR}"'
# This may or may not exist depending on build.sh version - try to replace if found
if text.count(libsyscall_installhdrs) == 1:
    # Keep it as-is (already using macosx SDK)
    print("Kept libsyscall installhdrs on macosx (host tool)")

# --- 3. Controlled compatibility include path for <Availability.h> ----------
# Insert AFTER build.sh's existing xcconfig seds (which redirect Kernel.framework
# and usr/local/include to FAKEROOT_DIR), so append the macOS SDK usr/include to
# HEADER_SEARCH_PATHS. macOS SDK Availability.h is Apple's public SDK header;
# it defines only availability macros and does not alter iOS target selection
# (target comes from SDKROOT/-miphoneos-version-min, not this header).
anchor = ('        sed -i \'\' \'s|$(SDKROOT)/usr/local/include|$(FAKEROOT_DIR)/usr/local/include|g\' '
          '"${SRCROOT}/xcodeconfig/libfirehose_kernel.xcconfig"\n')
assert text.count(anchor) == 1, 'libfirehose xcconfig sed anchor not found'
compat = (
    '        # iOS target: fakeroot KDK headers include <Availability.h>; the\n'
    '        # libfirehose xcconfig uses -nostdinc, so add the SDK usr/include.\n'
    '        IOS_SDK=$(xcrun -sdk iphoneos --show-sdk-path)\n'
    '        sed -i \'\' "s|HEADER_SEARCH_PATHS = \\(.*\\)$|HEADER_SEARCH_PATHS = \\1 $IOS_SDK/usr/include|" '
    '"${SRCROOT}/xcodeconfig/libfirehose_kernel.xcconfig"\n'
)
text = text.replace(anchor, anchor + compat)

path.write_text(text)
print('iOS target: kernel/jsondb -> SDKROOT=iphoneos; libfirehose -sdk iphoneos; '
      'Availability.h via SDK usr/include path (no SDK files modified)')
# --- ccache: masquerade symlink so CC stays a single executable path ---
# xcodebuild (migcom, libfirehose_kernel) cannot spawn CC="ccache /path/clang"
# because it treats CC as one path. A directory of clang->ccache symlinks put
# first in PATH gives ccache a single-path argv[0] and lets it find the real
# clang later in PATH.
old_block = ('    export CC="$(xcrun -find clang)"\n'
             '    export CXX="$(xcrun -find clang++)"')
assert text.count(old_block) == 1, 'CC/CXX export block changed'
new_block = (
    '    if command -v ccache >/dev/null; then\n'
    '        CCACHE_BIN=$(mktemp -d)/bin; mkdir -p "$CCACHE_BIN"\n'
    '        ln -sf "$(command -v ccache)" "$CCACHE_BIN/clang"\n'
    '        ln -sf "$(command -v ccache)" "$CCACHE_BIN/clang++"\n'
    '        export PATH="$CCACHE_BIN:$PATH"\n'
    '        export CC="$CCACHE_BIN/clang"\n'
    '        export CXX="$CCACHE_BIN/clang++"\n'
    '    else\n'
    '        export CC="$(xcrun -find clang)"\n'
    '        export CXX="$(xcrun -find clang++)"\n'
    '    fi')
text = text.replace(old_block, new_block)
for old in ('make install -j8 VERBOSE=YES "${CTF_TOOL_OVERRIDES[@]}" SDKROOT=iphoneos',
            'make install -j8 VERBOSE=YES "${CTF_TOOL_OVERRIDES[@]}" "${lib_make_args[@]}" SDKROOT=iphoneos'):
    assert text.count(old) == 1, f'ccache anchor not unique: {old}'
    text = text.replace(old, old.replace('SDKROOT=iphoneos', 'CC="${CC}" CXX="${CXX}" SDKROOT=iphoneos'))
print('ccache: masquerade CC/CXX for kernel and libkernel compiles')
# --- bash 3.2 (runner default now that brew bash is not installed) ---
# Under `set -u`, expanding an EMPTY array as "${arr[@]}" is fatal in bash 3.2.
# The set-u-safe form expands to nothing when the array is empty.
needle = '"${CTF_TOOL_OVERRIDES[@]}"'
safe = '${CTF_TOOL_OVERRIDES[@]+"${CTF_TOOL_OVERRIDES[@]}"}'
count = text.count(needle)
text = text.replace(needle, safe)
print(f'bash 3.2: made {count} CTF_TOOL_OVERRIDES expansions set -u safe')
path.write_text(text)
