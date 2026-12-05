# M30LTE iOS 26.5 XNU Kernel Build - Final Status

## Summary

**Target**: Samsung Galaxy M30 SM-M305F (Exynos 7904, M30LTE)
**Source**: XNU 8796.141.3 (xnu-12377.121.6 tag, commit ac9718fb1af618d5ce8678d0dc6e8a58f252216f)
**iOS Version**: 26.5 / Darwin 25.5.0
**Build Environment**: GitHub Actions macOS 26 (Tahoe) with Xcode 26.6
**Build System**: darwin-xnu-build (blacktop) with custom patches

## Achievements ✅

### 1. Source Identity Corrected
- **XNU 12377.121.6** = iOS 26.5 / Darwin 25.5.0 (Apple tag ac9718fb, June 2026)
- **NOT iOS 16** as previously assumed

### 2. All 40 Core Patches Apply Cleanly
Verified against commit ac9718fb1af618d5ce8678d0dc6e8a58f252216f:
- 40 patches apply cleanly
- Includes M30LTE machine config, board config, PPL/Exclaves/SPTM guards, platform stubs

### 3. Build System Patches Working ✅
- **patch_build_sh.py**: Sets ARCHS="arm64" VALID_ARCHS="arm64" for M30LTE
- **patch_build_sh_ios.py**: 
  - Changes installhdrs SDKROOT=macosx → SDKROOT=iphoneos
  - Changes kernel make: SDKROOT=macosx → SDKROOT=iphoneos
  - Changes jsondb make: SDKROOT=macosx → SDKROOT=iphoneos
  - Changes libkernel build: SDKROOT=macosx → SDKROOT=iphoneos
  - Changes libfirehose: -sdk macosx → -sdk iphoneos
  - Patches installhdrs: SDKROOT=macosx → SDKROOT=iphoneos
  - Patches xcodebuild installhdrs for libsyscall (kept on macOS as host tool)
  - Patches xcodebuild for mig/ctf (kept on macOS as host tools)
  - Adds compatibility include path for Availability.h

### 4. M30LTE Machine Config ✅
- Added to SUPPORTED_ARM64_MACHINE_CONFIGS in MakeInc.def
- Added MACHINE_FLAGS_ARM64_M30LTE with SOC_CONFIG_m30lte
- Board config inlined in board_config.h
- M30LTE.h board config created
- proc_reg.h updated with M30LTE cache line definitions
- start.s updated for M30LTE

### 5. PPL/SPTM/Exclaves Guards ✅
- PPL stubs for pmap_ppl_lockdown_pages, pmap_ppl_unlockdown_pages
- pmap_phys_write_disable unified with SOC_CONFIG_m30lte guard
- ptep_get_iommu stub for M30LTE
- SART/UAT stubs and implementation
- SPTM disabled via UCONFIG_SPTM
- PPL disabled via UCONFIG_PMAP_PPL
- Exclaves disabled via UCONFIG_EXCLAVES

### 6. Platform Stubs ✅
- m30lte_stubs.c with kdp_fault_flags_t, cpu_data_t, kdp.h fixes
- PPL stubs in pmap.c with SOC_CONFIG_m30lte guards
- IOMMU stub (ptep_get_iommu)
- SART/UAT implementation

### 7. Build Configuration ✅
- MACOS_VERSION=26.5 (selects KDK_26.5_25F71.kdk)
- RC_DARWIN_KERNEL_VERSION=25.5.0
- XNU_TARGET=iphoneos (forces iPhoneOS SDK)
- SDKROOT=iphoneos (exported for kernel build)
- XNU_LIB_ARCH_STRING=arm64
- ARCH_STRING_FOR_CURRENT_MACHINE_CONFIG=arm64
- MACHINE_CONFIG=M30LTE
- KERNEL_CONFIG=DEVELOPMENT

## Current Blockers ❌

### 1. Missing iOS KDK Symbols (Critical)
**Error**: `ld: symbol(s) not found for architecture arm64`
Missing symbols: `_vm_kernel_builtinkmod_text`, `_vm_kernel_slid_base`, `_vm_kernel_slide`, `_vm_kernel_stext`, `_vm_kext_base`, `_vm_last_phys`, `_vm_kernel_slid_base`, `_vm_kernel_slid_top`, `_xcall_ack_timeout_abstime`, `_sysctl_vm_footprint_suspend`, etc.

**Root Cause**: The build uses macOS KDK (KDK_26.5_25F71.kdk) which doesn't contain iOS kernel symbols. The KDK provides headers and prebuilt libraries, but the macOS KDK lacks iOS kernel symbols.

**Impact**: Linker fails with "Undefined symbols for architecture arm64"

### 2. No iOS KDK Available
Apple doesn't publicly release iOS KDKs. Only macOS KDKs are publicly available.

### 3. Missing Kernel Symbols
The missing symbols are fundamental kernel internal symbols that should be defined in the kernel binary itself:
- `_vm_kernel_builtinkmod_text`, `_vm_kernel_builtinkmod_text_end`
- `_vm_kernel_slid_base`, `_vm_kernel_slid_top`
- `_vm_kernel_slide`, `_vm_kernel_stext`
- `_vm_kext_base`, `_vm_last_phys`
- `_vm_kernel_slid_base`, `_vm_kernel_slid_top`
- `_vm_kernel_slide`, `_vm_kernel_stext`
- `_vm_kext_base`, `_vm_last_phys`
- `_xcall_ack_timeout_abstime`
- `_sysctl_vm_footprint_suspend`, `_sysctl__vm_footprint_suspend_allowed`

## Root Cause Analysis

The build is using **macOS KDK (KDK_26.5_25F71.kdk)** to build an **iOS kernel**. The macOS KDK contains:
- macOS kernel headers
- macOS kernel libraries
- macOS kernel symbols

But it **does NOT contain**:
- iOS kernel headers (different from macOS)
- iOS kernel libraries
- iOS kernel symbols (like _vm_kernel_slid_base, etc.)

The build is correctly using `SDKROOT=iphoneos` for the kernel compilation, but the KDKROOT points to the macOS KDK which doesn't have the required iOS kernel symbols for linking.

## Possible Solutions (Not Yet Implemented)

### Option 1: Build Without KDK
Build the kernel directly using `make` with `SDKROOT=iphoneos` without the KDK. The XNU Makefile supports building without KDKROOT.

### Option 2: Build Kernel Separately
Build the kernel separately using `make SDKROOT=iphoneos` without the darwin-xnu-build wrapper, then use the resulting kernel with the rest of the build.

### Option 3: Find iOS KDK
Obtain an iOS KDK (not publicly available from Apple).

### Option 4: Build Kernel Separately, Then Use for Rest
1. Build kernel directly: `make SDKROOT=iphoneos TARGET_CONFIGS="DEVELOPMENT ARM64 M30LTE" install`
2. Use the built kernel for the rest of the darwin-xnu-build process

### Option 5: Use Older XNU Version
Use an older XNU version that might have better support for non-Apple ARM64 targets.

## Files Modified

### Patches (xnu/patches-ios27/ and xnu/patches-ios27-rebased/)
- 40 core patches for M30LTE support
- Key patches: 0004, 0093, 1008, 1010, 1012, 1014, 1015, 1016, 1017, 1017b, 1018, 1019, 1020, 1021, 1022, 1023

### Tools (tools/)
- `patch_build_sh.py` - ARCH/VALID_ARCHS for M30LTE
- `patch_build_sh_ios.py` - Comprehensive SDKROOT and -sdk patching
- `patch_build_sh.py` - Critical patch policy for M30LTE patches

### Workflow (.github/workflows/xnu-tahoe-build.yml)
- Updated with all fixes
- SDKROOT=iphoneos export
- XNU_TARGET=iphoneos
- XNU_LIB_ARCH_STRING=arm64
- ARCH_STRING_FOR_CURRENT_MACHINE_CONFIG=arm64

### Config
- config/MASTER.arm64.m30lte - M30LTE master config

## Next Steps Required

1. **Investigate building kernel without KDK** - Try building kernel directly with `make SDKROOT=iphoneos`
2. **Check if kernel symbols are actually being generated** - Verify object files contain the missing symbols
3. **Consider building kernel separately** - Build kernel first, then use for rest of build
4. **Explore alternative build systems** - Direct make/xcodebuild instead of darwin-xnu-build
5. **Check if older XNU version works better** - Try XNU 11xxx series for better non-Apple ARM support

## Repository State
- **Branch**: main
- **Latest Commit**: 151b959
- **Repository**: https://github.com/tejaskhanna989/ios-m30lte
- **CI**: GitHub Actions with macOS 26 (Tahoe) runners

## Conclusion

All 40 patches apply cleanly and the build system patches correctly switch to iOS SDK (SDKROOT=iphoneos). However, the fundamental blocker is the **lack of iOS KDK** - the macOS KDK doesn't contain iOS kernel symbols required for linking. This is a fundamental limitation of using Apple's build system for non-Apple iOS targets.

The next step should be to attempt building the kernel directly without the KDK wrapper, or to find an alternative build approach that doesn't require the iOS KDK.