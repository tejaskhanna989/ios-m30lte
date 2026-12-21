# v66 Physical Test Protocol - UI Presentation Fixes

## Test Overview
This document outlines the testing protocol for iOS candidate v66, which includes UI presentation fixes and enhanced diagnostics.

## Test Objectives
1. **Validate UI presentation fixes** - Determine if lock screen displays correctly
2. **Collect diagnostic evidence** - Gather logs for UI presentation analysis
3. **Verify system stability** - Ensure no regressions in boot process
4. **Assess improvements** - Compare with previous v65 results

## Pre-Test Checklist
1. **Device Status**:
   - [ ] Device connected via USB
   - [ ] Device in download mode
   - [ ] Device identity verified: 320081735bb166a3
   - [ ] Battery level adequate (>50%)

2. **Environment Setup**:
   - [ ] fastboot command available
   - [ ] pstore capture tools ready
   - [ ] Serial connection established
   - [ ] Observation protocol documented

3. **Artifact Verification**:
   - [ ] Boot image SHA: f0d94f025e30e2719d7782deddd5438a54d0929168f7e8ec6b2b19f26b4f7c14
   - [ ] Kernel SHA: 0d7d42ee1849abcf70e2f5f1e706bcf9ae8a3aca7301e7ebb3fab99bdd4a1513
   - [ ] Test artifacts copied to test directory

## Test Execution Steps

### Step 1: Device Preparation
1. Connect device to USB
2. Verify device is in download mode
3. Record device serial number
4. Check battery level

### Step 2: Boot Image Flash
1. Navigate to test directory
2. Execute: `fastboot boot ios-boot.img`
3. Monitor boot sequence
4. Record any error messages

### Step 3: Boot Observation (15-20 minutes)
1. **Apple Logo Phase**:
   - [ ] Time to Apple logo: ______ seconds
   - [ ] Apple logo displays correctly: Yes/No
   - [ ] Any visual artifacts: Yes/No

2. **SpringBoard Phase**:
   - [ ] Time to SpringBoard: ______ seconds
   - [ ] SpringBoard launches: Yes/No
   - [ ] Any crashes: Yes/No
   - [ ] System responsive: Yes/No

3. **Lock Screen Phase**:
   - [ ] Time to lock screen: ______ seconds
   - [ ] Lock screen displays: Yes/No
   - [ ] Authentication prompt: Yes/No
   - [ ] Any UI issues: Yes/No

### Step 4: Diagnostic Evidence Collection
1. **pstore Logs**:
   - Capture pstore logs
   - Look for UI-related messages
   - Check for SpringBoardUI assertions
   - Note any framebuffer commit issues

2. **Serial Logs**:
   - Capture serial console output
   - Look for diagnostic messages
   - Check for system errors
   - Monitor resource usage

3. **System State**:
   - Record process list
   - Check memory usage
   - Monitor CPU utilization
   - Note any service failures

## Expected Diagnostic Messages
Based on v66 implementation, look for:
- `[SWEET UI]` prefix messages
- Framebuffer commit tracking
- SpringBoard initialization phases
- Lockscreen authentication status
- System readiness indicators

## Success Criteria
1. **Primary Success**: Lock screen displays correctly
2. **Secondary Success**: Enhanced diagnostics provide clear visibility into UI state
3. **Minimum Success**: No system crashes, boot process completes to Apple logo

## Failure Scenarios
1. **Boot Failure**: Device fails to boot to Apple logo
2. **UI Freeze**: System reaches Apple logo but freezes
3. **SpringBoard Crash**: SpringBoard fails to launch
4. **No Lock Screen**: System completes boot but lock screen doesn't appear

## Post-Test Analysis
1. **Compare with v65**: Note any improvements or regressions
2. **Review Diagnostic Logs**: Analyze UI presentation bottlenecks
3. **Document Findings**: Record observations and recommendations
4. **Determine Next Steps**: Plan for v67 if needed

## Timeline
- **Test Setup**: 5 minutes
- **Boot and Observation**: 15-20 minutes
- **Evidence Collection**: 5 minutes
- **Analysis**: 10 minutes
- **Total**: 30-40 minutes

## Notes
- This is a BOOT-only test, no permanent changes to device
- Android installation will be preserved
- Test can be repeated if needed
- Document all observations thoroughly