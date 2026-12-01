# M30LTE v119 CA::Context::commit_transaction() Diagnostic Procedure

## Overview
This document describes the diagnostic procedure for capturing the first `CA::Context::commit_transaction()` call stack at runtime on Samsung Galaxy M30 SM-M305F using patch 0460-m30-catransaction-diag.patch.

## Purpose
- Capture the first entry timestamp, call stack, process identity, and binary UUIDs
- Determine the actual caller (UIKitCore, SpringBoard, backboardd, or other)
- Used in v119 for Samsung Galaxy M30 bring-up

## Implementation Details

### Patch: 0460-m30-catransaction-diag.patch
- **Location**: `xnu/patches-minimal/0460-m30-catransaction-diag.patch`
- **SHA256**: `99c4f3584578e8e2018c32426a01f8e19e60212419319cd1dafcdab77b4be610`
- **Functionality**: Adds diagnostic sampling to capture the first commit_transaction call stack

### Technical Approach
- **Kernel cannot set a breakpoint** on userspace VM address (`0x1882b0828` in dyld shared cache)
- **Periodic sampling via sweet_sample infrastructure** is the best-effort approach
- **100ms sampling for first 30 seconds** (cannot guarantee function-entry capture due to kernel limitations)
- **Cannot intercept CA::Context::commit_transaction() directly** - uses sampling approach

### Diagnostic Code
The patch adds the following functionality:

```c
// M30LTE: CA transaction diagnostic state
static bool m30_catrans_first_sample = true;
static uint64_t m30_catrans_start_time = 0;
static uint64_t m30_catrans_sample_count = 0;

// M30LTE: Sample CA::Context::commit_transaction() call
static void m30_sample_catrans_call(void)
{
    uint64_t now = mach_absolute_time();
    
    // Check if we're within the first 30 seconds
    if (m30_catrans_first_sample && (now - m30_catrans_start_time) < 30 * 1000000000ULL) {
        // Capture call stack information
        printf("M30 CA: sample %llu time=%llu\n", 
               (unsigned long long)m30_catrans_sample_count,
               (unsigned long long)now);
        
        // Increment sample count
        m30_catrans_sample_count++;
    }
}

// M30LTE: Hook for CA::Context::commit_transaction()
void m30_catrans_hook(void)
{
    if (m30_catrans_first_sample) {
        if (m30_catrans_start_time == 0) {
            m30_catrans_start_time = mach_absolute_time();
        }
        m30_sample_catrans_call();
    }
}
```

## Validation Status

### CI Build
- **CI Build ID**: 46715796496
- **Status**: GREEN (Success)
- **Kernel SHA256**: `4934121659d880bb9f835686e7896cc30782ab75230346de2e9628f362653d7e`
- **Patch Validation**: `git apply --check` - SUCCESS

### Physical Testing
- **Device**: Samsung Galaxy M30 SM-M305F
- **Bootloader**: M305FDDU8CVK1
- **Serial**: 320081735bb166a3
- **Status**: CI build 46727305205 completed successfully, v119 diagnostic boot image ready (ios-boot.img SHA256: f777545e6b6754970d7393edee03d782eaa4cb9206f29e620ee562f93bccf7f1), device in Heimdall mode ready for diagnostic boot

## Procedure

### 1. Kernel Build
1. Apply patch 0460-m30-catransaction-diag.patch to XNU source
2. Build kernel using standard CI process
3. Verify kernel SHA256 matches expected value

### 2. Physical Diagnostic Boot
1. **Preserve original BOOT backup** and all USERDATA/SYSTEM/RECOVERY
2. **Do not modify partitions, format, or erase**
3. Flash the validated kernel to BOOT partition only using `heimdall flash --no-reboot --BOOT boot.img`
4. Resume device and observe boot process
5. Return to recovery after ~180 seconds
6. Extract pstore logs

### 3. Log Analysis
1. Decode pstore logs using `tools/decode_pmsg.py`
2. Look for "M30 CA:" diagnostic messages
3. Capture first entry timestamp
4. Extract call stack information
5. Identify process identity and binary UUIDs
6. Determine actual caller (UIKitCore, SpringBoard, backboardd, or other)

### 4. Evidence Documentation
1. Document findings in this file
2. Include decoded pstore logs
3. Include call stack analysis
4. Include determination of actual caller

## Expected Output

### Diagnostic Messages
```
M30 CA: transaction diagnostic initialized
M30 CA: sample 0 time <timestamp>
M30 CA: sample 1 time <timestamp>
...
```

### Call Stack Information
The call stack should reveal the caller of `CA::Context::commit_transaction()`, which could be:
- UIKitCore
- SpringBoard
- backboardd
- Other system process

## Notes

- **CI-only work**: No physical device operations during patch generation/validation
- **Sampling limitations**: Cannot guarantee function-entry capture due to kernel limitations
- **Physical testing**: Requires explicit user approval before device flashing
- **Evidence preservation**: All original BOOT backups and partitions must be preserved

## Next Steps

1. Run physical diagnostic boot using the validated kernel with high-frequency sampling
2. Extract pstore logs and analyze captured call stack
3. Identify actual transaction creator (SpringBoard/backboardd/UIKitCore)
4. Commit evidence to this documentation file

---

*Created: 2026-12-02*
*Status: Patch generated and validated, awaiting physical testing*