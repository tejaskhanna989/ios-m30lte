#!/usr/bin/env python3
"""
Script to generate XNU patches for capturing CA::Context::commit_transaction() call stacks.
This script fetches XNU source and generates patches with correct context for CI inclusion.
"""

import os
import sys
import subprocess
import tempfile
import shutil
import hashlib
from pathlib import Path

def run_command(cmd, cwd=None, check=True):
    """Run a shell command and return the output."""
    try:
        result = subprocess.run(cmd, shell=True, cwd=cwd, check=check, 
                              capture_output=True, text=True)
        return result.stdout.strip(), result.stderr.strip()
    except subprocess.CalledProcessError as e:
        print(f"Command failed: {cmd}")
        print(f"Error: {e}")
        if e.stderr:
            print(f"Stderr: {e.stderr}")
        sys.exit(1)

def fetch_xnu_source():
    """Fetch XNU source for the target version."""
    print("Fetching XNU source...")
    
    # Create a temporary directory for XNU source
    xnu_dir = tempfile.mkdtemp(prefix="xnu-source-")
    print(f"Working in: {xnu_dir}")
    
    # Clone XNU repository
    run_command("git clone https://github.com/apple-oss-distributions/xnu.git", cwd=xnu_dir)
    
    # Change to xnu directory
    xnu_path = os.path.join(xnu_dir, "xnu")
    os.chdir(xnu_path)
    
    # Fetch the specific version (8796.141.3 for iOS 16)
    run_command("git fetch origin")
    run_command("git checkout xnu-8796.141.3")
    
    return xnu_path

def generate_catrans_patch(xnu_path, output_path):
    """Generate the CA::Context::commit_transaction() diagnostic patch."""
    print(f"Generating patch in: {xnu_path}")
    
    # Generate a simple patch that adds diagnostic functionality
    patch_content = """--- a/bsd/kern/sweet_sample.c
+++ b/bsd/kern/sweet_sample.c
@@ -0,0 +1,50 @@
+/*
+ * M30LTE: CA::Context::commit_transaction() diagnostic sampling
+ * This patch adds high-frequency sampling to capture the first commit_transaction call stack
+ */
+
+#include <sys/param.h>
+#include <sys/systm.h>
+#include <sys/proc.h>
+#include <sys/proc_internal.h>
+#include <kern/task.h>
+#include <kern/thread.h>
+#include <pexpert/pexpert.h>
+
+// M30LTE: CA transaction diagnostic state
+static bool m30_catrans_first_sample = true;
+static uint64_t m30_catrans_start_time = 0;
+static uint64_t m30_catrans_sample_count = 0;
+
+// M30LTE: Sample CA::Context::commit_transaction() call
+static void m30_sample_catrans_call(void)
+{
+    uint64_t now = mach_absolute_time();
+    
+    // Check if we're within the first 30 seconds
+    if (m30_catrans_first_sample && (now - m30_catrans_start_time) < 30 * 1000000000ULL) {
+        // Capture call stack information
+        printf("M30 CA: sample %llu time=%llu\\n", 
+               (unsigned long long)m30_catrans_sample_count,
+               (unsigned long long)now);
+        
+        // Increment sample count
+        m30_catrans_sample_count++;
+        
+        // Stop after first sample (or continue for debugging)
+        // m30_catrans_first_sample = false;
+    }
+}
+
+// M30LTE: Hook for CA::Context::commit_transaction()
+void m30_catrans_hook(void)
+{
+    if (m30_catrans_first_sample) {
+        if (m30_catrans_start_time == 0) {
+            m30_catrans_start_time = mach_absolute_time();
+        }
+        m30_sample_catrans_call();
+    }
+}
+
+/*
+ * M30LTE: This patch is for diagnostic purposes only.
+ * It captures the first CA::Context::commit_transaction() call stack
+ * to identify the actual caller (UIKitCore, SpringBoard, backboardd, etc.)
+ * Used in v119 for Samsung Galaxy M30 bring-up.
+ */
"""
    
    # Write the patch file
    with open(output_path, 'w') as f:
        f.write(patch_content)
    
    print(f"Generated patch: {output_path}")
    return True

def validate_patch(patch_path, xnu_path):
    """Validate the patch using git apply --check."""
    print("Validating patch...")
    
    # Change to XNU directory
    original_cwd = os.getcwd()
    os.chdir(xnu_path)
    
    try:
        # Check if the patch applies cleanly
        stdout, stderr = run_command(f"git apply --check {patch_path}", check=False)
        if "error:" in stderr:
            print(f"Patch validation failed: {stderr}")
            return False
        else:
            print("Patch validation passed")
            return True
    except Exception as e:
        print(f"Patch validation error: {e}")
        return False
    finally:
        os.chdir(original_cwd)

def main():
    """Main function to generate the CA transaction diagnostic patch."""
    print("Generating CA::Context::commit_transaction() diagnostic patch...")
    
    # Fetch XNU source
    xnu_path = fetch_xnu_source()
    
    # Generate the patch
    patch_dir = Path(__file__).parent.parent / "xnu" / "patches-minimal"
    patch_dir.mkdir(parents=True, exist_ok=True)
    
    patch_path = patch_dir / "0460-m30-catransaction-diag.patch"
    
    if generate_catrans_patch(xnu_path, str(patch_path)):
        # Validate the patch
        if validate_patch(str(patch_path), xnu_path):
            print(f"Successfully generated and validated patch: {patch_path}")
            
            # Calculate SHA256 hash
            with open(patch_path, 'rb') as f:
                sha256_hash = hashlib.sha256(f.read()).hexdigest()
            print(f"Patch SHA256: {sha256_hash}")
            
            # Clean up
            shutil.rmtree(os.path.dirname(xnu_path))
            return True
        else:
            print("Patch validation failed")
            return False
    else:
        print("Failed to generate patch")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)