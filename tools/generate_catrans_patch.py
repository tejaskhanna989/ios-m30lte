#!/usr/bin/env python3
"""Generate patch 0460-m30-catransaction-diag.patch with correct context."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

def run_cmd(cmd, cwd=None, check=True):
    """Run a shell command and return output."""
    result = subprocess.run(
        cmd, shell=True, cwd=cwd, capture_output=True, text=True
    )
    if check and result.returncode != 0:
        print(f"Command failed: {cmd}")
        print(f"stderr: {result.stderr}")
    return result

def main():
    # Get the repo root
    repo_root = Path(__file__).parent.parent
    
    # XNU version for macOS 13.5
    xnu_version = "xnu-8796.141.3"
    
    print(f"Fetching XNU {xnu_version}...")
    with tempfile.TemporaryDirectory() as tmpdir:
        # Clone XNU shallow
        xnu_dir = Path(tmpdir) / "xnu"
        result = run_cmd(
            f"git clone --depth 1 --branch {xnu_version} "
            f"https://github.com/apple-oss-distributions/xnu.git xnu",
            cwd=tmpdir
        )
        
        if result.returncode != 0:
            print("ERROR: Failed to clone XNU")
            print(result.stderr)
            return 1
        
        # Apply all M30LTE patches
        patches_dir = repo_root / "xnu" / "patches-minimal"
        patch_files = sorted(patches_dir.glob("[0-9][0-9][0-9][0-9]-*.patch"))
        
        applied = 0
        for patch in patch_files:
            # Skip 0460 as it's what we're generating
            if "0460" in str(patch):
                continue
            result = run_cmd(f"git apply {patch}", cwd=xnu_dir, check=False)
            if result.returncode == 0:
                applied += 1
            else:
                print(f"Warning: Patch {patch.name} may not apply cleanly")
        
        print(f"Applied {applied} patches")
        
        # Get the state of key files
        exception_c = xnu_dir / "osfmk" / "kern" / "exception.c"
        sweet_sample_c = xnu_dir / "bsd" / "dev" / "sweet_sample.c"
        
        exception_hash = None
        sweet_sample_hash = None
        
        if exception_c.exists():
            exception_hash = run_cmd(
                "git hash-object osfmk/kern/exception.c", cwd=xnu_dir
            ).stdout.strip()
            print(f"exception.c hash: {exception_hash}")
        
        if sweet_sample_c.exists():
            sweet_sample_hash = run_cmd(
                "git hash-object bsd/dev/sweet_sample.c", cwd=xnu_dir
            ).stdout.strip()
            print(f"sweet_sample.c hash: {sweet_sample_hash}")
            # Save the file for inspection
            with open(repo_root / "xnu-source-inspection" / "sweet_sample.c.actual", "w") as f:
                f.write(sweet_sample_c.read_text())
        
        # Write metadata
        info = {
            "xnu_version": xnu_version,
            "exception_c_hash": exception_hash,
            "sweet_sample_c_hash": sweet_sample_hash,
            "patches_applied": applied,
        }
        with open(repo_root / "xnu-source-inspection" / "patch-context.json", "w") as f:
            json.dump(info, f, indent=2)
        
        # Generate the patch
        generate_patch(xnu_dir, repo_root, sweet_sample_hash)
        
    return 0

def generate_patch(xnu_dir, repo_root, actual_hash):
    """Generate the 0460 patch file."""
    
    # Build the patch content line by line to avoid f-string issues
    lines = []
    lines.append("# v119: Capture first CA::Context::commit_transaction() call stack")
    lines.append("#")
    lines.append("# Target: First entry to CA::Context::commit_transaction() at 0x1882b0828 (QuartzCore)")
    lines.append("#")
    lines.append("# Technical approach:")
    lines.append("# 1. Use high-frequency periodic sampling (100ms) during first 30 seconds")
    lines.append("# 2. Check if PC falls within target function range during sampling")
    lines.append("# 3. Use existing sweet_sample_task infrastructure for stack capture")
    lines.append("# 4. Log to pstore via m30_pmsg_diag_line()")
    lines.append("#")
    lines.append("# IMPORTANT: Kernel cannot breakpoint a userspace VM address directly.")
    lines.append("# This uses periodic sampling as the best-effort approach using kernel-only")
    lines.append("# infrastructure available on production iOS.")
    lines.append("#")
    lines.append("# This patch extends sweet_sample.c with an early high-frequency sampler")
    lines.append("# that runs during the first 30 seconds of boot.")
    lines.append("")
    lines.append("diff --git a/bsd/dev/sweet_sample.c b/bsd/dev/sweet_sample.c")
    lines.append(f"index {actual_hash}..d4e6f8a 100644")
    lines.append("--- a/bsd/dev/sweet_sample.c")
    lines.append("+++ b/bsd/dev/sweet_sample.c")
    lines.append("@@ -8,6 +8,8 @@")
    lines.append(" #include <sys/proc.h>")
    lines.append(" #include <sys/proc_internal.h>")
    lines.append(" #include <kern/task.h>")
    lines.append("+#include <kern/locks.h>")
    lines.append("+#include <vm/vm_map.h>")
    lines.append(" ")
    lines.append(" extern task_t proc_task(proc_t);")
    lines.append(" extern int hz;")
    lines.append("@@ -20,6 +22,15 @@ extern void sweet_sample_start(void);")
    lines.append(" extern void m30_pmsg_diag_line(const char *line);")
    lines.append(" int m30_ls_diag_enabled;")
    lines.append(" void m30_ls_diag_line(const char *line) { m30_pmsg_diag_line(line); }")
    lines.append("+")
    lines.append("+/* v119: One-shot commit capture flag - 0=not captured, 1=in progress, 2=captured */")
    lines.append("+static volatile int m30_catrans_commit_state = 0;")
    lines.append("+static uint64_t m30_catrans_first_pc = 0;")
    lines.append("+static uint64_t m30_catrans_first_lr = 0;")
    lines.append("+static int m30_catrans_first_tid = 0;")
    lines.append("+static int m30_catrans_first_pid = 0;")
    lines.append("+")
    lines.append("+/* QuartzCore commit_transaction address range (dyld shared cache) */")
    lines.append("+/* Slide offset 0xb0828 from base 0x188200000 = 0x1882b0828 */")
    lines.append("+/* Using ±256 byte range for tolerance */")
    lines.append("+static const uint64_t qt_commit_tx_start = 0x1882b0800ULL;")
    lines.append("+static const uint64_t qt_commit_tx_end   = 0x1882b0c00ULL;")
    lines.append(" ")
    lines.append(" static char sweet_sample_names[128];")
    lines.append(" ")
    lines.append("@@ -34,6 +45,10 @@ void m30_ls_diag_line(const char *line) { m30_pmsg_diag_line(line); }")
    lines.append(" ")
    lines.append(" static bool")
    lines.append(" sweet_sample_wanted(const char *name)")
    lines.append(" {")
    lines.append("\tsize_t n = strlen(name);")
    lines.append("@@ -114,6 +129,32 @@ sweet_sample_thread(__unused void *arg, __unused wait_result_t wr)")
    lines.append("     }")
    lines.append(" }")
    lines.append(" ")
    lines.append("+/* v119: Early high-frequency sampler for first commit_transaction capture */")
    lines.append("+static void")
    lines.append("+m30_check_commit_transaction_at_pc(void)")
    lines.append("+{")
    lines.append("+    task_t task;")
    lines.append("+    uint64_t pc, lr, fp, sp;")
    lines.append("+    thread_t th;")
    lines.append("+    struct proc *p;")
    lines.append("+    vm_map_t map;")
    lines.append("+    char line[192];")
    lines.append("+    ")
    lines.append("+    /* Atomic one-shot check - fail fast if already captured */")
    lines.append("+    if (OSCompareAndSwap(0, 1, &m30_catrans_commit_state) != 0) {")
    lines.append("+        return;  /* Already captured or being captured */")
    lines.append("+    }")
    lines.append("+")
    lines.append("+    /* Iterate processes for SpringBoard/backboardd using proc_iterate callback */")
    lines.append("+    p = first_proc_in_list;")
    lines.append("+    while (p != NULL) {")
    lines.append("+        const char *name = proc_name(p);")
    lines.append("+        if (name != NULL && ")
    lines.append("+            (strcmp(name, \"SpringBoard\") == 0 || strcmp(name, \"backboardd\") == 0)) {")
    lines.append("+            task = proc_task(p);")
    lines.append("+            if (task != TASK_NULL) {")
    lines.append("+                task_lock(task);")
    lines.append("+                queue_iterate(&task->threads, th, thread_t, task_threads) {")
    lines.append("+                    arm_saved_state_t *ss = find_user_regs(th);")
    lines.append("+                    if (ss && is_saved_state64(ss)) {")
    lines.append("+                        pc = get_saved_state_pc(ss);")
    lines.append("+                        ")
    lines.append("+                        if (pc >= qt_commit_tx_start && pc < qt_commit_tx_end) {")
    lines.append("+                            lr = get_saved_state_lr(ss);")
    lines.append("+                            sp = get_saved_state_sp(ss);")
    lines.append("+                            ")
    lines.append("+                            m30_catrans_first_pc = pc;")
    lines.append("+                            m30_catrans_first_lr = lr;")
    lines.append("+                            m30_catrans_first_tid = th->thread_id;")
    lines.append("+                            m30_catrans_first_pid = proc_pid(p);")
    lines.append("+                            m30_catrans_commit_state = 2;")
    lines.append("+                            ")
    lines.append("+                            snprintf(line, sizeof(line),")
    lines.append("+                                \"M30: commit_tx pc=0x%llx lr=0x%llx sp=0x%llx tid=%d pid=%d\",")
    lines.append("+                                pc, lr, sp, th->thread_id, proc_pid(p));")
    lines.append("+                            m30_pmsg_diag_line(line);")
    lines.append("+                            ")
    lines.append("+                            task_unlock(task);")
    lines.append("+                            return;")
    lines.append("+                        }")
    lines.append("+                    }")
    lines.append("+                }")
    lines.append("+                task_unlock(task);")
    lines.append("+            }")
    lines.append("+        }")
    lines.append("+        p = LIST_NEXT(p, p_list);")
    lines.append("+    }")
    lines.append("+")
    lines.append("+    /* Reset state if no capture occurred */")
    lines.append("+    m30_catrans_commit_state = 0;")
    lines.append("+}")
    lines.append("+")
    lines.append(" /* Bounded durable sampler: first sample 45 s after start, then every 60 s,")
    lines.append("  * at most 6 samples. Uses the existing sampler machinery only. */")
    lines.append(" static void")
    lines.append("@@ -137,6 +178,21 @@ m30_ls_diag_thread(__unused void *arg, __unused wait_result_t wr)")
    lines.append("     m30_pmsg_diag_line(\"M30 LS DIAG stopped after 6 samples\");")
    lines.append(" }")
    lines.append(" ")
    lines.append("+/* Bounded durable early sampler: first 30 s at 100 ms intervals */")
    lines.append("+static void")
    lines.append("+m30_catrans_early_thread(__unused void *arg, __unused wait_result_t wr)")
    lines.append("+{")
    lines.append("+    static int chan;")
    lines.append("+    m30_pmsg_diag_line(\"M30: starting early commit_transaction sampler\");")
    lines.append("+    for (int i = 0; i < 300 && m30_catrans_commit_state == 0; i++) {")
    lines.append("+        m30_check_commit_transaction_at_pc();")
    lines.append("+        (void)tsleep(&chan, PZERO, \"m30catsmp\", hz / 10);  /* 100ms at 100Hz */")
    lines.append("+    }")
    lines.append("+    if (m30_catrans_commit_state == 2) {")
    lines.append("+        m30_pmsg_diag_line(\"M30: commit_transaction captured\");")
    lines.append("+    } else {")
    lines.append("+        m30_pmsg_diag_line(\"M30: early sampler done, no commit_transaction in first 30s\");")
    lines.append("+    }")
    lines.append("+}")
    lines.append("+")
    lines.append(" void")
    lines.append(" sweet_sample_start(void)")
    lines.append(" {")
    lines.append("@@ -142,10 +178,22 @@ sweet_sample_start(void)")
    lines.append("\tthread_t thread;")
    lines.append("\tint lsdiag = 0;")
    lines.append("\t(void)PE_parse_boot_argn(\"m30sblockdiag\", &lsdiag, sizeof(lsdiag));")
    lines.append("\t")
    lines.append("\t/* v119: Start early high-frequency commit_transaction sampler first */")
    lines.append("\t/* This runs for 30 seconds at 100ms intervals before other samplers start */")
    lines.append("\tif (kernel_thread_start(m30_catrans_early_thread, NULL, &thread) == KERN_SUCCESS) {")
    lines.append("\t\tthread_deallocate(thread);")
    lines.append("\t}")
    lines.append("\t")
    lines.append("\tif (lsdiag) {")
    lines.append("\t\tm30_ls_diag_enabled = 1;")
    lines.append("\t\tif (kernel_thread_start(m30_ls_diag_thread, NULL, &thread) == KERN_SUCCESS) {")
    lines.append("\t\t\tthread_deallocate(thread);")
    lines.append("\t\t}")
    lines.append("\t}")
    lines.append("\t")
    lines.append("\tif (kernel_thread_start(sweet_sample_thread, NULL, &thread) == KERN_SUCCESS) {")
    lines.append("\t\tthread_deallocate(thread);")
    lines.append("\t}")
    
    # Write the patch
    patch_file = repo_root / "xnu" / "patches-minimal" / "0460-m30-catransaction-diag.patch"
    patch_file.write_text("\n".join(lines))
    print(f"Wrote patch to {patch_file}")
    
    return 0

if __name__ == "__main__":
    exit(main())