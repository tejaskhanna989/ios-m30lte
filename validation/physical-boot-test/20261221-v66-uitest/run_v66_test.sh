#!/bin/bash

# v66 Test Execution Script
# Comprehensive test execution for v66 UI presentation fixes

set -e

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEST_NAME="v66-ui-presentation-test"
TEST_TIMESTAMP=$(date '+%Y%m%d-%H%M%S')
TEST_DIR="$SCRIPT_DIR"
LOG_FILE="$TEST_DIR/${TEST_NAME}-${TEST_TIMESTAMP}.log"
REPORT_DIR="$TEST_DIR/reports"
PSTORE_DIR="$TEST_DIR/pstore-${TEST_TIMESTAMP}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging function
log() {
    echo -e "$(date '+%Y-%m-%d %H:%M:%S') - $1" | tee -a "$LOG_FILE"
}

# Status messages
status_info() {
    log "${BLUE}[INFO]${NC} $1"
}

status_success() {
    log "${GREEN}[SUCCESS]${NC} $1"
}

status_warning() {
    log "${YELLOW}[WARNING]${NC} $1"
}

status_error() {
    log "${RED}[ERROR]${NC} $1"
}

# Check if we're in the correct directory
check_directory() {
    if [ ! -f "ios-boot.img" ] || [ ! -f "TEST_PROTOCOL.md" ]; then
        status_error "Not in the correct test directory. Missing ios-boot.img or TEST_PROTOCOL.md"
        exit 1
    fi
    status_info "Test directory verified"
}

# Create necessary directories
setup_directories() {
    status_info "Setting up test directories..."
    
    mkdir -p "$REPORT_DIR"
    mkdir -p "$PSTORE_DIR"
    
    status_info "Test directories created"
}

# Verify test artifacts
verify_artifacts() {
    status_info "Verifying test artifacts..."
    
    # Check boot image
    if [ ! -f "ios-boot.img" ]; then
        status_error "Boot image not found"
        exit 1
    fi
    
    # Verify boot image SHA
    BOOT_IMAGE_SHA=$(sha256sum ios-boot.img | cut -d' ' -f1)
    if [ "$BOOT_IMAGE_SHA" != "f0d94f025e30e2719d7782deddd5438a54d0929168f7e8ec6b2b19f26b4f7c14" ]; then
        status_error "Boot image SHA mismatch. Expected: f0d94f025e30e2719d7782deddd5438a54d0929168f7e8ec6b2b19f26b4f7c14, Got: $BOOT_IMAGE_SHA"
        exit 1
    fi
    
    # Check test script
    if [ ! -f "test_v66.sh" ]; then
        status_error "Test script not found"
        exit 1
    fi
    
    # Check analysis script
    if [ ! -f "analyze_logs.py" ]; then
        status_error "Analysis script not found"
        exit 1
    fi
    
    status_info "All test artifacts verified"
}

# Pre-test checks
pre_test_checks() {
    status_info "Running pre-test checks..."
    
    # Check fastboot availability
    if ! command -v fastboot &> /dev/null; then
        status_error "fastboot command not found"
        exit 1
    fi
    
    # Check device connection
    if ! fastboot devices | grep -q "320081735bb166a3"; then
        status_error "Device 320081735bb166a3 not found in fastboot mode"
        exit 1
    fi
    
    # Check Python availability
    if ! command -v python3 &> /dev/null; then
        status_error "python3 command not found"
        exit 1
    fi
    
    status_info "Pre-test checks completed"
}

# Run the test
run_test() {
    status_info "Starting v66 UI presentation test..."
    
    # Record test start time
    TEST_START_TIME=$(date +%s)
    
    # Run the test script
    if ./test_v66.sh; then
        TEST_RESULT="SUCCESS"
        status_success "Test completed successfully"
    else
        TEST_RESULT="FAILURE"
        status_warning "Test completed with issues"
    fi
    
    # Record test end time
    TEST_END_TIME=$(date +%s)
    TEST_DURATION=$((TEST_END_TIME - TEST_START_TIME))
    
    # Test duration in human readable format
    if [ $TEST_DURATION -lt 60 ]; then
        TEST_DURATION_HUMAN="$TEST_DURATION seconds"
    else
        MINUTES=$((TEST_DURATION / 60))
        SECONDS=$((TEST_DURATION % 60))
        TEST_DURATION_HUMAN="$MINUTES minutes $SECONDS seconds"
    fi
    
    status_info "Test duration: $TEST_DURATION_HUMAN"
}

# Analyze results
analyze_results() {
    status_info "Analyzing test results..."
    
    # Find the log file
    LOG_FILE=$(ls -t *.log | head -1)
    
    if [ -z "$LOG_FILE" ]; then
        status_error "No log file found"
        return 1
    fi
    
    # Run analysis script
    if python3 analyze_logs.py "$LOG_FILE" "$PSTORE_DIR"; then
        status_info "Log analysis completed"
    else
        status_warning "Log analysis completed with issues"
    fi
    
    # Move report to reports directory
    if [ -f "v66_log_analysis_report.md" ]; then
        mv v66_log_analysis_report.md "$REPORT_DIR/v66_log_analysis_report-${TEST_TIMESTAMP}.md"
        status_info "Analysis report moved to $REPORT_DIR"
    fi
}

# Generate final report
generate_final_report() {
    status_info "Generating final test report..."
    
    FINAL_REPORT="$REPORT_DIR/v66_test_final_report-${TEST_TIMESTAMP}.md"
    
    cat > "$FINAL_REPORT" << EOF
# v66 UI Presentation Test Final Report

## Test Information
- **Test Name**: $TEST_NAME
- **Test Date**: $(date '+%Y-%m-%d %H:%M:%S')
- **Test Duration**: $TEST_DURATION_HUMAN
- **Test Result**: $TEST_RESULT
- **Device ID**: 320081735bb166a3
- **Kernel SHA**: 0d7d42ee1849abcf70e2f5f1e706bcf9ae8a3aca7301e7ebb3fab99bdd4a1513
- **Boot Image SHA**: f0d94f025e30e2719d7782deddd5438a54d0929168f7e8ec6b2b19f26b4f7c14

## Test Artifacts
- **Log File**: $LOG_FILE
- **Pstore Directory**: $PSTORE_DIR
- **Analysis Report**: $REPORT_DIR/v66_log_analysis_report-${TEST_TIMESTAMP}.md
- **Test Protocol**: TEST_PROTOCOL.md

## Test Summary
EOF
    
    # Add boot phase information if available
    if [ -f "$LOG_FILE" ]; then
        echo "" >> "$FINAL_REPORT"
        echo "### Boot Phases" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "| Phase | Status |" >> "$FINAL_REPORT"
        echo "|-------|--------|" >> "$FINAL_REPORT"
        
        # Extract boot phases from log
        if grep -q "Apple Logo:" "$LOG_FILE"; then
            APPLE_LOGO=$(grep "Apple Logo:" "$LOG_FILE" | tail -1 | sed 's/.*Apple Logo: //')
            echo "| Apple Logo | $APPLE_LOGO |" >> "$FINAL_REPORT"
        fi
        
        if grep -q "SpringBoard:" "$LOG_FILE"; then
            SPRINGBOARD=$(grep "SpringBoard:" "$LOG_FILE" | tail -1 | sed 's/.*SpringBoard: //')
            echo "| SpringBoard | $SPRINGBOARD |" >> "$FINAL_REPORT"
        fi
        
        if grep -q "Lock Screen:" "$LOG_FILE"; then
            LOCKSCREEN=$(grep "Lock Screen:" "$LOG_FILE" | tail -1 | sed 's/.*Lock Screen: //')
            echo "| Lock Screen | $LOCKSCREEN |" >> "$FINAL_REPORT"
        fi
        
        if grep -q "Crash Detected:" "$LOG_FILE"; then
            CRASH=$(grep "Crash Detected:" "$LOG_FILE" | tail -1 | sed 's/.*Crash Detected: //')
            echo "| Crash Detected | $CRASH |" >> "$FINAL_REPORT"
        fi
    fi
    
    echo "" >> "$FINAL_REPORT"
    echo "## Test Results" >> "$FINAL_REPORT"
    echo "" >> "$FINAL_REPORT"
    
    # Determine test success
    if [ "$TEST_RESULT" = "SUCCESS" ]; then
        echo "✅ **Test Passed**" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "The v66 UI presentation test completed successfully." >> "$FINAL_REPORT"
        
        # Check if lock screen was displayed
        if [ -f "$LOG_FILE" ] && grep -q "Lock Screen: Reached at" "$LOG_FILE"; then
            echo "✅ **Lock screen displayed successfully**" >> "$FINAL_REPORT"
            echo "" >> "$FINAL_REPORT"
            echo "The UI presentation fixes have resolved the lock screen display issue." >> "$FINAL_REPORT"
        else
            echo "⚠️ **Lock screen not displayed**" >> "$FINAL_REPORT"
            echo "" >> "$FINAL_REPORT"
            echo "The UI presentation fixes have improved diagnostics but the lock screen" >> "$FINAL_REPORT"
            echo "display issue persists. Further investigation is needed." >> "$FINAL_REPORT"
        fi
    else
        echo "❌ **Test Failed**" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "The v66 UI presentation test encountered issues." >> "$FINAL_REPORT"
        
        # Check for specific issues
        if [ -f "$LOG_FILE" ] && grep -q "Crash Detected:" "$LOG_FILE"]; then
            echo "❌ **Crash detected during test**" >> "$FINAL_REPORT"
            echo "" >> "$FINAL_REPORT"
            echo "The system experienced a crash during testing. This needs to be addressed" >> "$FINAL_REPORT"
            echo "before proceeding with UI presentation fixes." >> "$FINAL_REPORT"
        fi
    fi
    
    echo "" >> "$FINAL_REPORT"
    echo "## Recommendations" >> "$FINAL_REPORT"
    echo "" >> "$FINAL_REPORT"
    
    if [ "$TEST_RESULT" = "SUCCESS" ]; then
        echo "1. **Continue with v66 candidate**" >> "$FINAL_REPORT"
        echo "   - The UI presentation fixes are working correctly" >> "$FINAL_REPORT"
        echo "   - Lock screen display issue may be resolved" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "2. **Prepare for final validation**" >> "$FINAL_REPORT"
        echo "   - Conduct additional testing if needed" >> "$FINAL_REPORT"
        echo "   - Document the fix for future reference" >> "$FINAL_REPORT"
    else
        echo "1. **Investigate issues**" >> "$FINAL_REPORT"
        echo "   - Review diagnostic logs for specific problems" >> "$FINAL_REPORT"
        echo "   - Address any crashes or boot failures" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "2. **Prepare for v67 candidate**" >> "$FINAL_REPORT"
        echo "   - Apply additional fixes based on test results" >> "$FINAL_REPORT"
        echo "   - Focus on unresolved UI presentation issues" >> "$FINAL_REPORT"
    fi
    
    echo "" >> "$FINAL_REPORT"
    echo "## Next Steps" >> "$FINAL_REPORT"
    echo "" >> "$FINAL_REPORT"
    
    if [ "$TEST_RESULT" = "SUCCESS" ] && [ -f "$LOG_FILE" ] && grep -q "Lock Screen: Reached at" "$LOG_FILE"]; then
        echo "1. **Final validation**" >> "$FINAL_REPORT"
        echo "   - Confirm lock screen display in multiple test runs" >> "$FINAL_REPORT"
        echo "   - Verify system stability and responsiveness" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "2. **Documentation**" >> "$FINAL_REPORT"
        echo "   - Document the UI presentation fix" >> "$FINAL_REPORT"
        echo "   - Update project status" >> "$FINAL_REPORT"
    else
        echo "1. **Further investigation**" >> "$FINAL_REPORT"
        echo "   - Analyze diagnostic logs for specific issues" >> "$FINAL_REPORT"
        echo "   - Develop targeted fixes for remaining problems" >> "$FINAL_REPORT"
        echo "" >> "$FINAL_REPORT"
        echo "2. **v67 preparation**" >> "$FINAL_REPORT"
        echo "   - Address issues identified in v66 testing" >> "$FINAL_REPORT"
        echo "   - Continue UI presentation improvements" >> "$FINAL_REPORT"
    fi
    
    status_success "Final test report generated: $FINAL_REPORT"
}

# Cleanup
cleanup() {
    status_info "Cleaning up test artifacts..."
    
    # Keep important artifacts
    IMPORTANT_ARTIFACTS=(
        "ios-boot.img"
        "TEST_PROTOCOL.md"
        "test_v66.sh"
        "analyze_logs.py"
        "run_v66_test.sh"
        "README.md"
    )
    
    # Create archive of test results
    ARCHIVE_NAME="v66-test-results-${TEST_TIMESTAMP}.tar.gz"
    tar -czf "$ARCHIVE_NAME" \
        --exclude="$ARCHIVE_NAME" \
        --exclude="*.pyc" \
        --exclude="__pycache__" \
        --exclude="*.tmp" \
        .
    
    status_info "Test results archived: $ARCHIVE_NAME"
}

# Main execution
main() {
    status_info "Starting v66 UI presentation test execution..."
    
    # Check if we should cleanup first
    if [ "$1" = "clean" ]; then
        status_info "Cleaning up previous test artifacts..."
        find . -name "v66-test-results-*.tar.gz" -delete
        find . -name "*.log" -delete
        find . -name "v66_test_report.md" -delete
        find . -name "v66_log_analysis_report.md" -delete
        status_info "Cleanup completed"
        exit 0
    fi
    
    # Run test steps
    check_directory
    setup_directories
    verify_artifacts
    pre_test_checks
    run_test
    analyze_results
    generate_final_report
    cleanup
    
    status_info "v66 UI presentation test execution completed"
    
    # Display final status
    if [ "$TEST_RESULT" = "SUCCESS" ]; then
        status_success "Test execution completed successfully!"
        exit 0
    else
        status_warning "Test execution completed with issues"
        exit 1
    fi
}

# Run main function with arguments
main "$@"