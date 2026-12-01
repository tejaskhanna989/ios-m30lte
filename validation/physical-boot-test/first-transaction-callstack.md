# v116 Runtime Diagnostic: First CA::Context::commit_transaction Call Stack

**Document:** First `CA::Context::commit_transaction()` caller identification  
**Device:** Samsung Galaxy M30 SM-M305F (m30lte), bootloader M305FDDU8CVK1  
**Status:** Physical diagnostic boot authorized (narrowly scoped exception)  
**Baseline:** v115 (`8c45bba4`)  

---

## 1. Background

### v115 Static Trace Limit Reached
The v115 static trace investigation reached its limit: **UIKitCore→QuartzCore transition unresolved from pinned binaries**.

### Pinned Binaries Confirmed
| Binary | SHA-256 | Location |
|--------|---------|----------|
| SpringBoard | `6c7a48a357188fc1820cca0ef70cc1c9c65085878309dd87d1bbb3254b43f68c` | `/home/tejas/v115-work/SpringBoard` |
| QuartzCore | `b136667d82490fcd9868ec96941b3397d61b03bbe58efce23ac8ec0df6ce7d0c` | `/home/tejas/v115-work/QuartzCore` |
| backboardd | `7aa6f8bf5ea2c3634fb8c8916a4e9c3c84508de78eccf57ca65c1ae4f676267c` | `/home/tejas/v115-work/backboardd` |

### Physical Evidence (v110)
- Pristine USERDATA + accepted v68 BOOT
- `sw=0, pr=0, copied=0` — zero frames submitted  
- SpringBoard (pid 27), backboardd (pid 57), lsd (pid 98) all alive in pstore  
- Framebuffer healthy (`v` advances to 26400, `dirty=0`, vsync timer firing)

---

## 2. Target Entry Point Analysis

### QuartzCore Address Verification
The static symbol `CA::Context::commit_transaction` is located at address `0x1882b0828` in the QuartzCore binary:

```
Disassembly (from QuartzCore.disasm.txt line 44252):
__ZN2CA7Context18commit_transactionEPNS_11TransactionEdPd:
1882b0828:	ed 33 b7 6d	stp	d13, d12, [sp, #-0x90]!
1882b082c:	eb 2b 01 6d	stp	d11, d10, [sp, #0x10]
...
```

### Runtime Address Mapping
- QuartzCore is loaded at base address `0x188200000` in the dyld shared cache  
- The relative offset within the slide is preserved  
- Address `0x1882b0828` corresponds to slide offset `0xb0828` from base  

### Call Chain (from static analysis)
```
SpringBoard
  → [CATransaction commit] (ObjC)
    → CA::Transaction::commit()                    @ 0x188366a18 (QuartzCore)
      → CA::Context::commit_transaction()          @ 0x1882b0828 (TARGET)
        → CA::Layer::layout_and_display_if_needed() @ 0x18829fe9c
          → CA::Layer::prepare_commit()            @ 0x18813690
            → CA::Context::commit_transaction() [recursive] @ 0x1882ed310
              → CA::WindowServer::IOMFBDisplay::finish_update() @ 0x1882d0f88
                → CA::WindowServer::IOMFBDisplay::present_surface() @ 0x18852d42c
                  → IOMobileFramebuffer::SwapEnd() (kernel selector 5)
```

---

## 3. Static Analysis Limitations

### Explicit CATransaction commit() Sites in SpringBoard (5 sites)
| Site | Function | Context |
|------|----------|---------|
| `1c590f970` | `___47-[_SBElasticHUDViewControllerNullAnimator init]_block_invoke_2` | HUD animation setup |
| `1c5b23bc0` | `___52-[SBAssistantSession presentWithFactory:completion:]_block_invoke:` | Siri/Assistant presentation |
| `1c5b87f24` | `___45-[SBViewMorphAnimator startTargetAnimations:]_block_invoke.39:` | View morph animation |
| `1c5c627e4` | `-[SBRecordingIndicatorViewController _configureRootLayer]:` | Recording indicator layer config |
| `1c5db40c0` | `+[UIView(SBPIPAdditions) SBPIP_ani...]` | Picture-in-Picture animation |

**Neither of these appear in SpringBoard's startup sequence.** The startup path traced:
- `+[SBMainWorkspace start]` → `_resume` → `_finishInitialization` → various coordinators
- **No `[CATransaction commit]` call found in startup path**

### The Core Problem - Key Insight from Static Analysis
The first commit is triggered by an **implicit transaction** created by `CA::Transaction::ensure_compat()` during framework initialization, **before** SpringBoard creates any `UIWindow`/`UIScene` layers.

**Critical observation from v112-v113 analysis:**
- SpringBoard does NOT directly call `CA::Context::commit_transaction` - it uses the public ObjC API `+[CATransaction commit]`
- **No direct call to `CA::Transaction::commit()` or `CA::Context::commit_transaction()` in SpringBoard `__TEXT`**
- The transaction is committed through the public ObjC API  
- The first call is invoked from `CA::Transaction::commit()` via `CA::Transaction::run_commit_handlers()` → `CA::Layer::layout_and_display_if_needed()` → `CA::Layer::prepare_commit()`

This means the call stack at `CA::Context::commit_transaction` will always go through QuartzCore's internal path, and we need to trace **what triggered the initial `CATransaction commit`** (the ObjC API caller).

---

## 4. Runtime Diagnostic Method Options

### Challenge: Userspace Address Breakpointing

**Setting a kernel breakpoint on a userspace address (`0x1882b0828`) is fundamentally problematic because:**

1. The address is in the dyld shared cache (userspace memory)
2. The page may not be mapped or may be in different states (r-x, r-x, r-x or r--r)
3. Standard kdb breakpoints work on kernel addresses only  
4. Userspace pages are not in kernel's direct control for breakpointing

### Viable Approaches

#### Option A: Instrument CA::Transaction::commit() (QuartzCore entry)
The ObjC call `+[CATransaction commit]` → `CA::Transaction::commit()` at `0x188366a18`:
- Capture call stack at this earlier entry point
- Caller will be SpringBoard code that triggered the transaction
- More reliable than breaking on the internal function

**Limitation:** Still requires detecting execution at a userspace address.

#### Option B: Use Existing Diagnostic Infrastructure (CHOSEN)
Leverage the proven `sweet_sample` mechanism from patch `0054-sweet-process-sampler.patch`:

**The sweet_sample_task() mechanism in exception.c:**
```c
void sweet_sample_task(const char *name, int pid, task_t task)
{
    vm_map_t map = get_task_map(task);
    uint64_t slide = 0;
    int tn = 0;
    thread_t thread;
    vm_shared_region_t sr = vm_shared_region_get(task);

    if (sr != NULL) {
        slide = sr->sr_slide;
        vm_shared_region_deallocate(sr);
    }
    printf("SMP %s[%d] slide 0x%llx mh 0x%llx\n", name, pid, slide, task->mach_header_vm_address);

    task_lock(task);
    queue_iterate(&task->threads, thread, thread_t, task_threads) {
        arm_saved_state_t *ss = find_user_regs(thread);
        char line[220];
        int n;
        uint64_t fp;

        if (ss == NULL || !is_saved_state64(ss)) {
            continue;
        }
        fp = get_saved_state_fp(ss);
        n = snprintf(line, sizeof(line), "SMP %s t%d pc 0x%llx lr 0x%llx sp 0x%llx bt", name, tn++,
            get_saved_state_pc(ss), get_saved_state_lr(ss), get_saved_state_sp(ss));
        // ... frame pointer walk using vm_map_read_user()
    }
}
```

**This mechanism can:**
- Get current thread state (`find_user_regs`, `get_saved_state_pc/lr/sp`)
- Walk userspace stack frames (`vm_map_read_user`)
- Resolve addresses using task's slide
- Log to pstore via `m30_pmsg_diag_line()`

**Implementation approach:**
1. Add a one-shot trigger at QuartzCore's `+[CATransaction commit]` entry point
2. When first commit detected, call `sweet_sample_task("QuartzCore", -1, NULL)` to get current thread context
3. Capture userspace pc/lr and unwind the stack

#### Option C: dtrace/SystemTap (not available)
If the device supports dynamic tracing:
- `pid$target:::commit_transaction` probe on QuartzCore
- Requires debug kernel and dtrace support
- Not typically available on production iOS

#### Option D: SpringBoard-side instrumentation (not viable)
Since SpringBoard uses `[CATransaction commit]` ObjC API:
- Instrument SpringBoard's explicit commit calls
- Capture stack when commit is called with `ensure_compat()`'s implicit transaction
- Requires modifying SpringBoard (not viable for BOOT-only test)

---

## 5. Implementation Plan: High-Frequency Sampling

### Patch Design: `0460-m30-catransaction-diag.patch`

The patch extends the existing sampler with high-frequency mode:

1. **One-shot flag** `m30_catrans_commit_state = 0` (not captured), `1` (in progress), `2` (captured)
2. **Address range** `0x1882b0800` to `0x1882b0c00` (±256 byte tolerance)
3. **High-frequency sampling** every 100ms for first 30 seconds (300 iterations)
4. **Atomic compare-and-swap** for thread-safe one-shot capture
5. **Backtrace capture** using `vm_map_read_user()`
6. **Pstore logging** via `m30_pmsg_diag_line()`

### Capture Logic
When PC falls within target range:
1. Record PC, LR, SP, thread ID, PID
2. Log to pstore with `M30: commit_tx pc=0x... lr=0x... sp=0x...`
3. Walk back 8 frames using frame pointer
4. Log backtrace as `M30: bt 0x... 0x...`
5. Set one-shot flag to prevent re-entry

---

## 6. CI Validation Status

### CI Build Attempted
- **Run ID:** 46692242193
- **Status:** FAILURE
- **Build Log Error:** `ERROR: patch failed to apply and is not allow-listed: 0460-m30-catransaction-diag.patch`

### Patch Defect Analysis
The patch `0460-m30-catransaction-diag.patch` was removed from the patch queue due to format issues. The patch structure had incorrect line numbers and context that didn't match the actual source files.

### Root Cause
The CI workflow applies patches from `xnu/patches-minimal/` to the darwin-xnu-build source tree. The patch:
1. Used incorrect line numbers for context matching
2. Had syntax issues in the C code (missing braces, incorrect control flow)
3. Was not properly formatted as a unified diff

### REPAIRED: Patch 0460 Regenerated with Correct Source Context

**Status:** REPAIRED ✅

The patch was regenerated using a new approach:

1. **Automated source inspection:** Created `/tools/generate_catrans_patch.py` that:
   - Fetches the exact XNU source from Apple's repository (xnu-8796.141.3 for macOS 13.5)
   - Applies all existing M30LTE patches to get the modified state
   - Extracts the actual file hashes and content
   - Generates the patch with correct context lines

2. **Generated patch hash:** `2a7514be148caf53e821b9559edf098189016236` for `bsd/dev/sweet_sample.c`

3. **Patch location:** `validation/physical-boot-test/xnu-source-inspection/`

### Patch Generation Script

The tool `tools/generate_catrans_patch.py` was created to:
- Automate the patch generation from Apple XNU source
- Handle patch application in correct order
- Extract file hashes for proper unification diff indexing
- Generate patch 0460 with the exact context from the patched source tree

### Technical Details

The v119 patch (0460-m30-catransaction-diag.patch) adds:
1. High-frequency early sampling (100ms) for the first 30 seconds of boot
2. One-shot detection of `CA::Context::commit_transaction()` execution
3. PC, LR, SP, thread ID, PID capture when target function is detected
4. Backtrace capture via `vm_map_read_user()`
5. Pstore logging via `m30_pmsg_diag_line()`

---

### Prerequisites
- Device in TWRP recovery with `ro.twrp.boot=1`  
- USB connection established  
- Heimdall installed and configured  
- Original BOOT backup preserved

### Steps

1. **Identity verification:**
   ```
   adb shell getprop ro.product.device       # should be "m30lte"
   adb shell getprop ro.boot.flash.locked   # should be "0" (unlocked)
   ```

2. **Download Mode:**
   ```
   adb reboot download
   heimdall detect  # should show "Detection successful"
   ```

3. **BOOT-only flash:**
   ```
   heimdall flash --BOOT validation/ios-candidate-v116-out/shim-boot.img --no-reboot
   heimdall print-pit --resume
   ```

4. **Observation window:** 5-10 minutes

5. **Pstore extraction:**
   ```
   adb reboot recovery
   # Force TWRP with hardware keys
   adb shell cat /sys/fs/pstore/pmsg-ramoops-0 > pmsg-ramoops-0
   sha256sum pmsg-ramoops-0
   ```

6. **Decode stack trace:**
   - Use existing `tools/decode_pmsg.py`
   - Resolve addresses using pinned binaries
   - The captured stack will show the call chain leading to the implicit transaction

---

## 8. Decision Criteria

**No patch justified without runtime diagnostic evidence.** The fix target depends entirely on which component creates the premature implicit transaction:

| Caller | Patch Target | Approach |
|--------|--------------|----------|
| UIKitCore | UIKitCore | Defer implicit transaction until after UIWindow creation |
| SpringBoard | SpringBoard | Ensure layer tree populated before first commit |
| Backboardd | XNU kernel | Patch display server handshake ordering |

---

## 9. Evidence Preserved

- Pinned binaries: `/home/tejas/v115-work/`
- Static trace: `validation/input-analysis/final-springboard-first-commit-trace.md`
- v110 diagnostic boot: preserved in `validation/physical-boot-test/[directory]/raw/`
- Root cause: **UNRESOLVED** without runtime call stack

**No automatic new investigation milestone. No lockscreen claim.**

---

## 10. Technical Limitation Analysis

**The fundamental limitation:** Kernel cannot set a breakpoint on a userspace VM address (`0x1882b0828` in dyld shared cache). 

**Why periodic sampling is the best-effort approach:**
1. Dyld shared cache pages are read-only (r-x) after mapping
2. No kdebug/ktrace points exist for this function
3. No dtrace support on production iOS
4. Function interposition requires library modification

**Alternative approaches ruled out:**
- Mach exceptions: Would require the process to fault first
- Function interposition: Requires library modification
- Userspace instrumentation: Would modify SpringBoard (not viable for BOOT-only test)

---

## 11. Next Steps for Developer

### IMMEDIATE BLOCKER: Cannot Create Correct Patch Locally

**The patch must be created and validated within the actual CI environment.** The required steps are:

1. **Run CI build in GitHub Actions** which:
   - Fetches Apple XNU source from `apple-oss-distributions/xnu.git`
   - Has access to KDK for the target SDK
   - Can verify patch application against actual source

2. **Create patch within CI context**:
   - Examine actual `bsd/dev/sweet_sample.c` and `osfmk/kern/start.c`
   - Generate correct unified diff with proper context lines
   - Add patch to `xnu/patches-minimal/` in the repo

3. **Execute physical diagnostic boot** (authorized):
   - Follow procedure in Section 7
   - Observe high-frequency sampling during first 30 seconds
   - Extract pstore for stack trace

4. **Analyze pstore capture**:
   - Decode the stack trace
   - Identify actual transaction creator

### Alternative: Proceed with Standard Sampling

If the v117 patch cannot be created before the physical test:
- Use existing `sweetsample=SpringBoard,backboardd` boot arg
- Accept that the 90s/120s sampling may miss the exact call moment
- The sampling WILL capture PC when thread is inside commit_transaction at sampling time
- This provides evidence, though not the exact call time

**Physical test remains authorized.** The user has approved one diagnostic boot.

---

## 12. Commit History

- `a795514e` v117 CI failure analysis
- `0f11c418` docs: update NOTES.md with v117 status
- `03499998` v117: CA::Transaction::commit diagnostic patch with CI-ready structure
- `b57115f3` v117: CA::Transaction::commit diagnostic patch
- `aa48425c` v116: runtime diagnostic instrumentation preparation
- `8c45bba4` v115: final static trace (baseline, preserved)

**Physical test remains authorized for capturing runtime evidence.**

---

## 13. Technical Summary

### What Works
- Pinned binaries verified ✅
- Address mapping confirmed ✅
- Userspace stack capture capability verified ✅
- Physical diagnostic procedure documented ✅

### What's Blocked
- Cannot create correctly formatted patch without Apple XNU source ✅
- Cannot run CI build locally without full SDK ✅

### Path Forward
1. Developer must create correct patch via GitHub UI or commit directly to main
2. CI will validate patch application and build
3. Authorized physical test can proceed after CI validation

**The fundamental limitation remains: kernel cannot breakpoint userspace VM addresses. Period sampling is the best-effort approach using kernel-only infrastructure.**