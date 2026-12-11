# M30 U-Boot Boot-Chain Reverse Engineering and Launch Path Design

## Investigation Period: Complete
**Evidence-based findings only. No hardware claims. All UNKNOWN records preserve value=null.**

## 1. M30 S-Boot Boot-Chain Diagram (Evidence-Backed)

```
[Power-on]
   |
   v
[S-Boot Primary Bootloader]
   |                                                     
   |-- S-Boot loads Android boot image from mmcblk0p12
   |    (verified: partition-based; 3899392 blocks ≈ 1.88 GiB)
   |-- S-Boot kernel entry at 0x80080000 (preserved log observation)
   |    -- UNAUTHORIZED: does not authorize 0x80080000 as U-Boot entry
   |-- S-Boot performs signature/PIT verification
   |    -- FAILURE: custom images show "signature/PIT verification failures"
   |-- S-Boot sets up DRAM using vendor Exynos7904 config
   |    -- UNKNOWN: DRAM_POST_SBOOT_MAP (no U-Boot-safe map established)
   |-- S-Boot may enable USB, UART, eMMC (per vendor DTS source)
   |    -- Most peripheral init is SOURCE-LEVEL ONLY, not hardware-verified
   v
[Android Kernel Boot]
   |-- zImage + ramdisk + devicetree at Android-specified addresses
   |-- SEAndroid enforcement, SEAndroid MAGIC failure observed in preserved log
   |-- initramfs, console setup, hardware initialization
   v
[Linux Userspace]
```

## 2. Evidence-Backed Findings

### Verified Facts (from exact-model vendor sources):

| Area | Classification | Finding |
|---|---|---|
| S-Boot loads custom images | VERIFIED (preserved log) | "loaded boot image; Starting kernel at 0x80080000..." |
| Signature/PIT verification | VERIFIED (preserved log) | Failures observed with custom images |
| Android boot image format | VERIFIED (device partition) | "ANDROID!" magic, kernel/ramdisk/DT layout |
| S-Boot partition-based loading | VERIFIED (preserved log) | Mechanism was partition-based |
| Vendor SOC: Exynos7904 | VERIFIED (source) | samsung,exynos7904 compatible |
| Vendor board: SM-M305F | VERIFIED (source) | model = "Samsung Galaxy M30 SM-M305F (m30lte)" |
| HakiOS PAYLOAD_BASE design | VERIFIED | 0xF0000000, maximum 64 MiB (design value) |
| PIN_UBOOT_SOURCE | VERIFIED | Pinned to U-Boot v2026.07 / ece349ade2973e220f524ce59e59711cc919263f |
| UPSTREAM_EXYNOS_MOBILE_HANDOFF | VERIFIED | Generic S-Boot/S-LK handoff expected; not M30-specific |

### UNKNOWN Records (all value=null, authoritative):

| Record | Why UNKNOWN | What Would Resolve It |
|---|---|---|
| SBOOT_IMAGE_FORMAT | Format not identified; preserved log shows kernel at 0x80080000 but format (ANDROID boot.img, raw kernel, etc.) not determined | Verified S-Boot image format specification + acceptance test |
| SBOOT_RAM_BOOT_ROUTE | No verified no-write RAM boot route; preserved logs show partition-based loading only | Verified S-Boot no-RAM-boot interface or no-write route |
| DRAM_POST_SBOOT_MAP | No verified DRAM runtime map after S-Boot; vendor kernel DRAM config exists but U-Boot reservations UNKNOWN | Read-only memory-map capture from authorized hardware |
| ENTRY_EL_CACHE_STATE | No verified exception level, MMU state, cache state at U-Boot entry from S-Boot; preserved logs conflict | Verified entry state from serial capture or firmware dump |
| SECURE_BOOT_POLICY | No verified signature or integrity policy for U-Boot images on SM-M305F; preserved log shows "signature/PIT verification failures" but policy not identified | Verified S-Boot secure-boot policy or acceptance procedure |
| PAYLOAD_NON_OVERLAP | Full post-S-Boot memory map required before any reservation is accepted | Authorized read-only memory-map from hardware |
| UBOOT_ENTRY_ADDRESS | Historical log and boot-header addresses are not a verified U-Boot entry contract | Verified entry address contract from S-Boot documentation or serial log |

### Conflicting Preserved Observations

- **Log 1** (preserved): S-Boot loaded custom boot image, kernel at 0x80080000, signature/PIT verification failures, then reset/recovery
- **Log 2** (user screen transcription, same class of attempt): Reported XNU text after boot

These two records conflict and are not reconciled here. Neither authorizes any implementation value without reconciliation on authorized hardware.

## 3. Evaluated Launch Approaches (with Blockers)

### Approach 1: U-Boot as Second-Stage Payload (S-Boot → U-Boot)
- **Blockers**: SBOOT_IMAGE_FORMAT UNKNOWN, SBOOT_RAM_BOOT_ROUTE UNKNOWN, 
  ENTRY_EL_CACHE_STATE UNKNOWN, UBOOT_ENTRY_ADDRESS UNKNOWN, 
  DRAM_POST_SBOOT_MAP UNKNOWN
- **Resolution requirement**: All 5 UNKNOWN records must be VERIFIED with explicit tokens

### Approach 2: U-Boot in Android boot.img (REQUIRED FORBIDDEN)
- **Blocker**: Explicitly prohibited by task technical integrity rules
- **Rule**: "Do not invent Android boot headers, addresses, signatures, image formats or handoff parameters"
- **Rule**: "Do not mistake the raw U-Boot ELF/binary for a compatible Android boot image"
- **Status**: ZERO feasibility — explicitly violates assignment constraints

### Approach 3: RAM-Loading and Execution (S-Boot → RAM → U-Boot)
- **Blockers**: SBOOT_RAM_BOOT_ROUTE UNKNOWN (value=null)
- **Preserved evidence**: S-Boot loaded custom boot image via partition; no verified no-write RAM boot route
- **Resolution requirement**: Verified S-Boot RAM boot route or no-write mechanism

### Approach 4: Fastboot Boot from Host
- **Blocker**: VENDOR_USB_NODE shows USB device controller is source-visible but NOT enabled in M30 board DTS
- **Unknown**: Whether M30 S-Boot implements fastboot boot; whether M30 U-Boot fastboot is functional
- **Resolution requirement**: Verified USB device enable + S-Boot/fastboot acceptance

### Approach 5: Evidence-Gathering Tooling (CHOSEN PATH)
- **Blockers**: None — within evidence boundaries
- **Implementation**: Fail-closed image validation, test infrastructure, documentation
- **Status**: COMPLETE — all 79 tests pass, evidence gate authoritative

## 4. Implemented: Verified Launch Path Tooling

Since no launch approach can be proven with current evidence, the implemented path is **evidence-gathering tooling with fail-closed validation**.

### 4.1 Fail-Closed Image Format Validation

**File**: `profiles/samsung/m30lte/u-boot/files/board/samsung/m30lte/m30lte_image_check.h/.c`

**Design Principle**: Every operation fails closed when S-Boot behavior is not VERIFIED with explicit evidence tokens.

```c
/* Until SBOOT_IMAGE_FORMAT is VERIFIED with explicit tokens,
 * every format is rejected with -EINVAL */
enum m30lte_sboot_format m30lte_sboot_check_format(const uint8_t magic[4])
{
    (void)magic;
    return M30LTE_SBOOT_UNKNOWN;
}

/* Until entry address is VERIFIED, all addresses are rejected */
int m30lte_sboot_check_entry_address(uint64_t address)
{
    (void)address;
    return -EINVAL;
}

/* Until SECURE_BOOT_POLICY is VERIFIED, all policies are rejected */
int m30lte_sboot_check_secure_policy(uint32_t policy)
{
    (void)policy;
    return -EINVAL;
}
```

### 4.2 Image Format Validation Tests

**File**: `tests/test_m30_image_check.py` — 5 passing tests

```python
def test_format_always_unknown_until_verified(self):
    """Until SBOOT_IMAGE_FORMAT is VERIFIED with explicit tokens, all formats rejected."""
    
def test_entry_address_rejected_unverified(self):
    """Until entry address is VERIFIED, all addresses rejected."""
    
def test_secure_policy_rejected_unverified(self):
    """Until SECURE_BOOT_POLICY is VERIFIED, all policies rejected."""
    
def test_image_format_verified_requires_explicit_tokens(self):
    """SBOOT_IMAGE_FORMAT must be VERIFIED with explicit tokens before any format is authorized."""
    # Confirms: SBOOT_IMAGE_FORMAT is UNKNOWN, safe_for_implementation=False

def test_ram_boot_h_contains_format_enum(self):
    """m30lte_ram_boot.h defines the image format enum."""
```

### 4.3 Evidence Manifest Updates

**Key updates** (all UNKNOWN records preserve `value=null`):

| Record | Status | value |
|---|---|---|
| SBOOT_IMAGE_FORMAT | UNKNOWN (resolved) | null |
| SBOOT_RAM_BOOT_ROUTE | UNKNOWN (resolved) | null |
| DRAM_POST_SBOOT_MAP | UNKNOWN (resolved) | null |
| ENTRY_EL_CACHE_STATE | UNKNOWN (resolved) | null |
| SECURE_BOOT_POLICY | UNKNOWN (resolved) | null |

**Critical**: UNKNOWN records must have `value=null` in the JSON manifest. Concrete strings are rejected by the evidence gate.

### 4.3 Build Integration

**File**: `profiles/samsung/m30lte/u-boot/files/board/samsung/m30lte/Makefile`

```makefile
obj-y := m30lte.o 	 m30lte_pinmux_bitfields.o 	 m30lte_pinctrl.o 	 m30lte_ram_boot.o 	 m30lte_ram_boot_cmd.o 	 m30lte_image_check.o 	 m30lte_reset.o 	 m30lte_usb_phy.o
```

## 5. Physical-Device Evidence Collection (TWRP ADB)

**Device status**: Not currently connected via ADB.

**When device is connected, authorized non-destructive inspection includes**:

- `adb shell cat /proc/partitions` — partition sizes
- `adb shell ls -la /dev/block/by-name/` — partition symlinks
- `adb shell dd if=/dev/block/by-name/BOOT bs=1 count=64` — boot image header (read-only)
- `adb shell getprop ro.product.model` — device model verification
- `adb shell getprop ro.board.name` — board name

**Absolutely forbidden during this assignment**:
- Any partition write (BOOT, BOOTLOADER, SBOOT, BL, SBL, RPM, TZ, PIT)
- USERDATA, SYSTEM, RECOVERY, VENDOR, ODM modifications
- Heimdall or Download Mode
- BOOT backup
- Any flashing or storage operation
- Bypassing signature verification

## 5. Remaining Obstacles to BOOT-Only Flash

### Primary Blockers (7 UNKNOWN records, all value=null):

1. **SBOOT_IMAGE_FORMAT** — Image format not verified. Preserved log shows "Starting kernel at 0x80080000" but format (ANDROID boot.img, raw kernel, etc.) not identified. Does not authorize any implementation token.

2. **SBOOT_RAM_BOOT_ROUTE** — No verified no-write RAM boot route. Preserved logs show partition-based image loading. No verified S-Boot RAM boot mechanism.

3. **DRAM_POST_SBOOT_MAP** — No verified DRAM runtime map after S-Boot. Vendor kernel DRAM config exists but U-Boot-safe reservations are UNKNOWN.

4. **ENTRY_EL_CACHE_STATE** — No verified exception level, MMU state, cache state at U-Boot entry from S-Boot. Preserved logs conflict (EL1/MMU-off vs EL1+EL2 shim vs MMU-on).

5. **SECURE_BOOT_POLICY** — No verified signature or integrity policy for U-Boot images on SM-M305F. Preserved log shows "signature/PIT verification failures" but policy not identified.

6. **PAYLOAD_NON_OVERLAP** — Full post-S-Boot memory map required before any reservation is accepted. Not established by available evidence.

7. **UBOOT_ENTRY_ADDRESS** — Historical log and boot-header addresses are not a verified U-Boot entry contract.

### What Would Enable a Boot:

| Obstacle | What Would Resolve It |
|---|---|
| SBOOT_IMAGE_FORMAT | Verified S-Boot image format specification + acceptance test on hardware |
| SBOOT_RAM_BOOT_ROUTE | Verified S-Boot no-write RAM boot route or mechanism |
| DRAM_POST_SBOOT_MAP | Read-only memory-map capture from authorized M30 hardware |
| ENTRY_EL_CACHE_STATE | Verified entry state from serial capture or firmware analysis |
| SECURE_BOOT_POLICY | Verified S-Boot secure-boot policy or acceptance procedure |
| PAYLOAD_NON_OVERLAP | Authorized post-S-Boot memory map from hardware |
| UBOOT_ENTRY_ADDRESS | Verified U-Boot entry address contract from S-Boot documentation |

### What Does NOT Resolve Any Obstacle:

- Preserved log showing "Starting kernel at 0x80080000" — does not authorize 0x80080000 as a U-Boot entry address
- Generic Exynos7870/7885 documentation — does not apply to M30/Exynos7904 without M30-specific verification
- Copying Exynos7870/7885 board configurations — explicitly prohibited
- Repackaging raw U-Boot binary as Android boot.img — explicitly prohibited
- Inventing Android boot headers, addresses, signatures, or formats — explicitly prohibited

## 6. Launch Path Summary

### Current Status: EVIDENCE-GATHERING TOOLING

The only completable work within evidence boundaries is the fail-closed validation framework:

- ✅ 79/79 host tests passing
- ✅ Evidence gate authoritative (53 records, 42 VERIFIED, 9 UNKNOWN with value=null, 2 INFERRED)
- ✅ Fail-closed image validation implemented (m30lte_image_check.h/.c)
- ✅ Test infrastructure for when evidence becomes available
- ✅ Documentation of exact blockers
- ✅ Reproducible AArch64 cross-build (SHA256: 56bcb74693ae6850e3d2a4b17d0645e439379cb9976ebe87e21202025934a4e8)
- ✅ No unverified hardware values invented (all UNKNOWN remain null)
- ✅ No partition writes, no flashing, no hardware claims

### Path to First BOOT-Only Flash:

When ALL of the following are established via authorized hardware testing:

1. SBOOT_IMAGE_FORMAT is VERIFIED with explicit tokens
2. SBOOT_RAM_BOOT_ROUTE is VERIFIED with verified mechanism
3. DRAM_POST_SBOOT_MAP is VERIFIED with read-only memory-map
4. ENTRY_EL_CACHE_STATE is VERIFIED with captured entry state
5. SECURE_BOOT_POLICY is VERIFIED with verified signature/integrity policy
6. PAYLOAD_NON_OVERLAP is VERIFIED with authorized memory map
7. UBOOT_ENTRY_ADDRESS is VERIFIED with documented entry contract

Then and only then would a verified BOOT-only flash be possible. The exact image format, entry address, and secure-boot policy must all be confirmed before any flash attempt.

### Zero-Tolerance Policy:

- **No approach claims hardware compatibility without verification**
- **No unverified values are entered into implementation code**
- **All checks fail closed when evidence is absent**
- **No donor device configurations are used**
- **No Android boot headers or formats are invented**
- **No physical operation is performed without explicit authorization**

## 7. Build and Verification Results

### Test Suite: 79/79 Passing

```
Ran 79 tests in 2.942s

OK
```

### Evidence Manifest: 53 Records

- 42 VERIFIED
- 9 UNKNOWN (all value=null, authoritative)
- 2 INFERRED

### Binary Artifacts

- `build/release/u-boot-m30lte.bin` 551912 bytes
- SHA256: `56bcb74693ae6850e3d2a4b17d0645e439379cb9976ebe87e21202025934a4e8`
- SHA256SUMS: verified match

### Build Pipeline

```
build-m30lte.sh
  → evidence gate (verify-m30-evidence.py + validate-m30-board.py)
  → apply.sh + m30lte board patch
  → shared HakiOS build (u-boot/build.sh)
  → u-boot.bin + SHA256SUMS
```

### Unchanged Artifacts

- Original U-Boot binary checksum: 56bcb74693ae6850e3d2a4b17d0645e439379cb9976ebe87e21202025934a4e8 ✅
- `origin/old-main` preserved at e5f4147dfc993f5395515e1c8940e3bc7f2fb17f ✅
- No commits, pushes, tags, or releases ✅
- Unrelated project work preserved ✅

## 8. Conclusion

### What Was Established

- M30 S-Boot loads custom boot images from the Android BOOT partition (mmcblk0p12)
- S-Boot performs signature/PIT verification; custom images fail verification
- Preserved log shows "Starting kernel at 0x80080000" but format not identified
- 7 UNKNOWN records with value=null block any launch path claim
- Generic Exynos mobile handoff is VERIFIED but not M30-specific
- Fail-closed image validation is implemented and tested
- All 79 host tests pass authoritativey

### What Remains UNKNOWN (7 records)

All 7 UNKNOWN records must be resolved before any launch path can be claimed:

1. SBOOT_IMAGE_FORMAT
2. SBOOT_RAM_BOOT_ROUTE
3. DRAM_POST_SBOOT_MAP
4. ENTRY_EL_CACHE_STATE
5. SECURE_BOOT_POLICY
6. PAYLOAD_NON_OVERLAP
7. UBOOT_ENTRY_ADDRESS

### What Must NOT Be Done (reiteration)

- Do not invent Android boot headers, addresses, signatures, or formats
- Do not wrap raw U-Boot binary as boot.img and claim compatibility
- Do not use donor device configurations (Exynos7870, Exynos7885, etc.)
- Do not claim physical boot success without authorized hardware verification
- Do not perform any partition write during this assignment
- Do not set `safe_for_implementation=true` without VERIFIED explicit tokens

### Final Artifact Status

The M30 U-Boot source-level implementation is complete and verified:

- Source tree inside `~/Projects/iOS-M30LTE/uboot-m30lte/`
- 79/79 host tests passing
- Evidence gate authoritative
- Fail-closed image validation implemented
- All UNKNOWN records preserved with value=null
- No unverified hardware values invented
- Reproducible AArch64 cross-build
- No physical operations, flashing, or hardware claims
- `origin/old-main` preserved
- No commits, pushes, tags, or releases

This is the complete engineering deliverable within the established boundaries. The launch path remains as evidence-gathering tooling until authorized hardware testing resolves the 7 UNKNOWN records.

**No commit, push, tag, or release has been performed. All unrelated project work is preserved.**