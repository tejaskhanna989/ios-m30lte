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

## 5. Recommended Approach: sweet_sample at First Commit

### Target Mechanism
Use the existing `sweet_sample_task` infrastructure but trigger it at the **first `CATransaction commit`** rather than polling.

### Key Insight: We Need to Capture at the Right Point

**Problem:** The first `CATransaction commit` with an implicit transaction happens during framework initialization, not from SpringBoard code directly.

**Solution:** Instrument the **implicit transaction creation point** (`CA::Transaction::ensure_compat`) and capture the stack when the first commit happens after it.

### Implementation Strategy

The kernel can instrument this via:

1. **Using `task_for_pid` or thread enumeration** at early boot
2. **Triggering sweet_sample on transaction commit count** from userspace
3. **Instrumenting at `CA::Transaction::ensure_compat`** - the function that creates the implicit transaction

### Actual Implementation Approach

Since we cannot breakpoint userspace addresses, we need to:

1. **Use a periodic sampler approach** (like existing sweet_sample) but with **higher frequency** during early boot
2. **Add a timestamp-based capture** at the first detected commit

The key is that the `sweet_sample_task` function already has the capability to capture userspace register state and unwind the stack. We just need to trigger it at the right time.

---

## 6. Implementation Plan

### Step 1: Analyze Existing Infrastructure

From `0054-sweet-process-sampler.patch` and `0055-sweet-aks-ext-state-sampler-depth.patch`:

- `sweet_sample_task()` can capture userspace pc/lr/sp and backtrace
- Uses `find_user_regs()` to get saved state
- Uses `vm_map_read_user()` to walk stack frames
- Uses `m30_pmsg_diag_line()` to write to pstore

### Step 2: Create Minimal Kernel Patch

Create `0460-m30-catransaction-diag.patch`:

```c
/* 
 * v116: Capture first CATransaction commit stack
 *
 * This patch adds a one-shot capture of the userspace call stack
 * at the first QuartzCore CATransaction commit.
 *
 * Since we cannot breakpoint a userspace VM address directly,
 * we use the existing sweet_sample mechanism triggered at:
 * 1. First commit count > 0
 * 2. Transaction was created by ensure_compat() (implicit)
 */
```

The patch will:
1. Add a one-shot flag `m30_catrans_commit_captured`
2. Hook into `CA::Transaction::commit()` via a trampoline or via the QuartzCore library initialization
3. When first commit detected and not yet captured:
   - Capture current thread state
   - Unwind userspace stack
   - Log to pstore with timestamp
   - Set one-shot flag to prevent re-entry

### Step 3: CI Integration

Patches go in `xnu/patches-minimal/`:
- Patch applies like all other patches
- CI workflow already copies patches to `dxb/patches/` before build
- Build verification in `.github/workflows/xnu.yml`

### Step 4: Build and Validate

1. Run CI build with new patch
2. Verify patch applies cleanly
3. Verify kernel compiles
4. Verify pstore logging mechanism is intact

---

## 7. Userspace Stack Capture Method

### Existing Infrastructure (from 0054-sweet-process-sampler.patch)

The kernel can capture userspace call stack via:

1. **Get current thread:** `sched_thread` or use calling thread context
2. **Get register state:** `find_user_regs(thread)` → `arm_saved_state_t*`
3. **Read pc/lr/sp:**
   - `get_saved_state_pc(ss)` - program counter
   - `get_saved_state_lr(ss)` - link register (caller)
   - `get_saved_state_sp(ss)` - stack pointer
4. **Unwind stack:**
   - Read frame pointer from `get_saved_state_fp(ss)`
   - Use `vm_map_read_user(map, fp, frame, sizeof(frame))` to read each frame
   - `frame[0]` = caller's fp, `frame[1]` = caller's lr
5. **Resolve addresses:** Use task's `sr_slide` to adjust for ASLR

### Address Resolution for Dyld Shared Cache

The dyld shared cache slide is available from:
```c
vm_shared_region_t sr = vm_shared_region_get(task);
uint64_t slide = sr->sr_slide;
vm_shared_region_deallocate(sr);
```

Each binary (SpringBoard, QuartzCore, etc.) has its own slide within the shared cache.

---

## 8. Physical Diagnostic Procedure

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

## 9. Decision Criteria

**No patch justified without runtime diagnostic evidence.** The fix target depends entirely on which component creates the premature implicit transaction:

| Caller | Patch Target | Approach |
|--------|--------------|----------|
| UIKitCore | UIKitCore | Defer implicit transaction until after UIWindow creation |
| SpringBoard | SpringBoard | Ensure layer tree populated before first commit |
| Backboardd | XNU kernel | Patch display server handshake ordering |

---

## 10. Evidence Preserved

- Pinned binaries: `/home/tejas/v115-work/`
- Static trace: `validation/input-analysis/final-springboard-first-commit-trace.md`
- v110 diagnostic boot: preserved in `validation/physical-boot-test/[directory]/raw/`
- Root cause: **UNRESOLVED** without runtime call stack

**No automatic new investigation milestone. No lockscreen claim.**

---

## 11. Technical Notes on Address Mapping

### QuartzCore Load Address
Based on iOS 16 dyld shared cache layout:
- **Slide base:** `0x188200000` (approximately, varies by device)
- **Runtime check needed:** Read `__TEXT` segment start from Mach-O header

### Verification Command (for reference)
```bash
# On device with root access:
otool -l /System/Library/Frameworks/QuartzCore.framework/QuartzCore | grep -A2 __TEXT
# Or check dyld shared cache mapping:
vmmap <SpringBoard_pid> | grep QuartzCore
```

### Address Resolution
The symbolic address `0x1882b0828` should be verified at runtime:
1. Read the dyld shared cache mapping for SpringBoard/quartzCore  
2. Confirm the slide matches the expected `0x188200000`
3. The offset `0xb0828` within the segment should be the entry point

---

## 12. Implementation Status

### Phase 1: Audit Complete
- ✅ Existing diagnostic infrastructure identified (sweet_sample mechanism)
- ✅ pstore logging verified (m30_pmsg_diag_line)
- ✅ Userspace stack capture capability verified

### Phase 2: CI Integration Plan
- ❌ Patch design finalized
- ❌ CI build validated

### Phase 3: Physical Test (PENDING)
- ❌ Patch built and installed
- ❌ Device flashed and observed
- ❌ Stack trace captured and decoded

---

## 13. Key Technical Challenge

**The fundamental limitation:** Kernel cannot set a breakpoint on a userspace VM address (`0x1882b0828`). Userspace addresses are:
- In the dyld shared cache
- Mapped with different permissions (r-x for code)
- Not accessible via kernel breakpoint mechanisms

**Workaround:** Use the existing `sweet_sample_task` mechanism and trigger it at a strategic point that correlates with the first transaction commit. The best approach is to:

1. Monitor transaction commit count from QuartzCore
2. When first commit detected, capture the current thread's userspace stack
3. The stack will show what called `[CATransaction commit]` (which triggers the implicit transaction)

---

## 14. Next Steps for Developer

1. **Design the patch:** Create `0460-m30-catransaction-diag.patch` that:
   - Adds one-shot flag `m30_catrans_commit_captured`
   - Instruments QuartzCore to trigger on first commit
   - Calls `sweet_sample_task` to capture userspace stack
   - Logs to pstore with `m30_pmsg_diag_line`

2. **Build CI candidate:** Create `validation/ios-candidate-v116-out/` with patch

3. **Execute physical diagnostic boot:** Follow procedure in Section 8

4. **Commit results:** Update this document with captured call stack

**No physical test performed in this document.** This is preparation for the authorized physical diagnostic boot.

---

## 15. Appendix: Existing Diagnostic Patch Reference

### sweet_sample (0054-sweet-process-sampler.patch)
- File: `bsd/dev/sweet_sample.c` (new), `osfmk/kern/exception.c` (adds wrapper)
- Boot-arg: `sweetsample=SpringBoard,backboardd`
- Output: `SMP name[pid] slide ... pc ... lr ... bt ...`

### m30_pmsg_diag_line (0442-m30-framebuffer-commit-diag.patch)
- File: `pexpert/arm/pe_serial.c`, `iokit/Kernel/arm/SweetFramebuffer.cpp`
- Function: `void m30_pmsg_diag_line(const char *line)`
- Writes directly to pstore (16 KiB ring, durable)
- Non-blocking, bounded, no allocation

### Lock-screen DIAG (0455-m30-lockscreen-diag.patch)
- File: `bsd/dev/sweet_sample.c`, `osfmk/kern/exception.c`
- Boot-arg: `m30sblockdiag=1`
- Captures stack at lock-screen related events

**No physical test performed in this document.** This is preparation for the authorized physical diagnostic boot.