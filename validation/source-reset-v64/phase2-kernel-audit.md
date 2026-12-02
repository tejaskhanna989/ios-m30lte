# Phase 2 — v64 KERNEL-side iOS lockscreen presentation substrate: read-only audit

Date: 2026-12-02. Scope: `/home/tejas/Projects/m30lte-ios` at source baseline `49e8e046fe72fa827d2101ad0bf2635b1c393505`; patch set `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/` (163 `.patch` + 3 `.sh` = 166 files). No source file, device, build, or boot operation was performed. No UI success is claimed anywhere in this document.

Line numbers below are **patch-file line numbers** (`sed`-visible lines in the patch), not post-application source line numbers, unless explicitly noted.

## 0. Baseline verification

- `git log -1 --format=%H` at the parent validation commit is `789584f00370028e6e6bbda5d520ea36e9654da7`; `xnu/patches-minimal/` contains exactly 163 patches + 3 shell stages, matching the v64 count certified in `/home/tejas/Projects/m30lte-ios/validation/source-reset-v64/phase1-report.md:44`.
- `/home/tejas/Projects/m30lte-ios/validation/source-reset-v64/phase1-report.md:46-50` lists the nine patches that do **not** exist at v64: `0442`, `0443`, `0444`, `0445`, `0451`, `0453`, `0454`, `0455`, `0460`. None were used as evidence here.
- Board selection: `MACHINE_FLAGS_ARM64_M30LTE = -DARM64_BOARD_CONFIG_A5XELTE -DARM64_BOARD_CONFIG_M30LTE ...` — `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0400-m30lte-board-target.patch:195-201`. Therefore both `ARM64_BOARD_CONFIG_A5XELTE` and `ARM64_BOARD_CONFIG_M30LTE` branches are live; `SWEET` is also defined as a compatibility macro in `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0402-m30lte-board-config-header.patch:14-17`.

## 1. Display surface creation

**Class and service matching**

- Class `AppleCLCD : IOMobileFramebuffer : IOService` is *created from scratch* in `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0046-sweet-iosurface-iomfb.patch:73-107`. `IOMobileFramebuffer` itself is a locally declared stub subclass of `IOService` (`0046:73-77`).
- `AppleCLCD::start(IOService *provider)` (`0046:132-174`) takes the panel geometry from `PE_current_console()` (`0046:140-144`), creates the surface with `sweet_surface_create_physical(fPhys, fWidth, fHeight, fRowBytes, SWEET_FB_FORMAT_BGRA)` (`0046:151`), maps the pixels into kernel VA (`fPixels = fSurface->kernelAddress()`, `0046:152`), creates a 60 Hz `IOTimerEventSource` (`0046:160-165`, `SWEET_FB_VSYNC_US = 16667` at `0046:69`), publishes `kIOUserClientClassKey = "IOMobileFramebufferUserClient"` (`0046:167`), and calls `registerService()` (`0046:170`).
- On M30LTE the donor `PE_current_console` values are overridden with verified constants: `fPhys = M30LTE_FB_PA`, `fWidth = 1080`, `fHeight = 2340`, `fRowBytes = 4320` — `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0403-m30lte-hardware-overrides.patch:159-178`; constants `0xec000000`, `1080`, `2340`, `4320`, dot pitch `409` at `0403:381-387` (originally `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0402-m30lte-board-config-header.patch:33-39`).
- IOKit matching: the config table entry is `IOClass = AppleCLCD`, `IOProviderClass = IOPlatformDevice`, and on M30LTE `IONameMatch = 'm30lte,display'` — `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/9999e-m30-platform-expert-match.patch:32-42` (the generic/`A5XELTE` variants are `0046:1447-1451` and `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0109-a5xelte-decon-iosurface-bridge.patch:82-98`). `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/9998c-m30-adt-restore-call.patch:13-20` restores the packaged ADT before `pe_identify_machine()` parses it. `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0046-sweet-iosurface-iomfb.patch:466-482` makes `SweetPlatformExpert::processTopLevel()` publish `/arm-io` children as nubs so built-in drivers can match them.

**Panel IOSurface and format**

- `sweet_surface_create_physical()` (`0046:717-739`) builds a `SweetSurface` with `bytesPerElement = 4`, `elementWidth = elementHeight = 1`, `pixelFormat` = `SWEET_FB_FORMAT_BGRA = 0x42475241` (`0046:71`, `0046:730`), `allocSize = round_page(bytesPerRow * height)`, and memory from `IOMemoryDescriptor::withPhysicalAddress(phys, allocSize, kIODirectionInOut)` (`0046:731-732`). It is inserted into the global id table with a valid `state` page (registry id stored at offset 0, `0046:607-623`, `0046:697-715`).
- The pixel format is a fourcc `'BGRA'`; the kernel performs **no channel conversion** — `present()` copies `w * 4` bytes verbatim (`0046:296-302`).
- The logical size reported to userland on M30LTE is the physical size: the iPhone-X masquerade from `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0061-sweet-iphone-x-display-size.patch:5-21,33-49` is wrapped in `#if !defined(ARM64_BOARD_CONFIG_A5XELTE)` by `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0109-a5xelte-decon-iosurface-bridge.patch:47-59`, so `fLogicalW/H = 1080/2340`, `fOffX = fOffY = 0`. `kSweetFBGetDisplaySize` (selector 8) returns those logical values (`0046:412-416`, modified at `0061:81-91`).
- `GetDotPitch` (selector 28) returns `M30LTE_FB_DOT_PITCH` = 409 (`0046:421-424`; override at `0403:148-158`).

**How backboardd gets the surface**

- User-client selector table in `AppleCLCD` (`0046:53-63`): `kSweetFBGetLayerDefaultSurface = 3`, `SwapBegin = 4`, `SwapEnd = 5`, `SwapWait = 6`, `GetID = 7`, `GetDisplaySize = 8`, `IsMainDisplay = 18`, `GetDotPitch = 28`, `Notifications = 72`. Selector 12 (`RequestPowerChange`) is added by `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0079-sweet-display-power.patch:19-26`.
- Selector 3 returns `sweet_surface_port_in_task(fFB->fSurface, fTask)` (`0046:387-390`), i.e. a Mach port name for the **panel-memory surface itself**, created in the calling client's task via `IOUserClient::copyPortNameForObjectInTask()` (`0046:741-747`). `fTask` is `owningTask` recorded in `initWithTask` (`0046:307-315`). The user client is opened by the `IOMobileFramebuffer.framework` client (backboardd); `IOSurface.framework` then resolves it with selector 34 (`kSweetSurfaceLookupFromPort`) on `IOCoreSurfaceRoot`'s `IOSurfaceRootUserClient` (`0046:1230-1240`), whose service is registered by `IOCoreSurfaceRoot::start()` (`0046:870-890`, config entry `0046:1438-1446`).
- Surface lock result layout returned to the framework is `sweet_surface_fill_result()` (`0046:1047-1082`): `+0x00` pixels VA, `+0x08` state VA (registry id at `+0`, seed at `+0xc`), `+0x10` timestamps, `+0x18` id, `+0x1c/+0x34` allocSize, `+0x20` width, `+0x24` height, `+0x28` bytesPerRow, `+0x30` pixelFormat, `+0x38` planeCount, etc. Result size `0xa68` (`0046:550`). If a client already holds the surface, `0068:42-66` writes `~0ULL` at `+0x00` so the framework reuses its cached `IOSurfaceClient` (avoids a second mapping/release that had unmapped memory under backboardd).

## 2. Framebuffer submission

- Record size `SWEET_FB_SWAP_REC_SIZE = 0x46c`, four layers (`0046:65-66`). Documented layout (`0046:20-23`):
  - `+0x50` swap id,
  - `+0x54 + 4*layer` IOSurface id (layers 0–3),
  - `+0x64 + 16*layer` source rect `a` (int x, y, w, h),
  - `+0xc4 + 16*layer` destination rect `b` (int x, y, w, h),
  - `+0x104` enabled-layer mask.
  - **Exact code note:** the per-layer spacing is the decimal expression `16 * layer` (0x10 bytes), not 0x40 (`0046:245-246`), so the rect slots for layers 1–3 overlap the following layer's bytes at 0x74/0xd4 etc. This is what the v64 code literally computes; no reinterpretation is applied here.
- `SwapBegin` (selector 4): increments `fFB->fSwapID` under `fFB->fLock` and returns it as `scalarOutput[0]` (`0046:391-396`). It does not allocate or touch pixels.
- `SwapEnd` (selector 5, `0046:397-407`): rejects `structureInputDescriptor != NULL` and `structureInputSize < 0x46c` with `kIOReturnBadArgument`; otherwise `memcpy(rec, args->structureInput, 0x46c)` into a **kernel stack buffer** and calls `fFB->swap(rec)`.
- At the original `0046` revision, `swap()` performed the panel copy itself (`0046:227-305`). At v64 this was split by `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0056-sweet-fb-throttled-present.patch:52-84`: `swap()` now only does `IOLockLock(fLock); memcpy(fPending, rec, 0x46c); fDirty = true; IOLockUnlock(fLock);` plus a 1000-swap counter log (`0056:62-75`). Fields `fPending[0x46c]`, `fDirty`, `fFlushTicks` are declared at `0056:5-18`. Therefore **SwapEnd stages the record; it does not copy pixels at v64**.
- Layer gating and copy (`AppleCLCD::present(const uint8_t *rec)`, formerly `swap()`, `0046:227-305`):
  - `mask = get32(rec, 0x104)` (`0046:231`); skip layer unless `mask & (1u << layer)` and `id != 0` (`0046:243-253`).
  - `s = sweet_surface_copy(id)` (`0046:254`); skip if `s == NULL` or `s == fSurface`, i.e. never copy the panel onto itself (`0046:262-265`).
  - Source/dest rects: `sx,sy` from `a+0,+4`; `dx,dy,w,h` from `b+0,+4,+8,+12` (`0046:247-249`). Default `w,h` to the surface size when non-positive (`0046:268-271`); clamp negative origins to 0 (`0046:272-277`), then clamp to source and panel bounds (`0046:278-289`).
  - Require `bytesPerElement == 4`, `elementWidth == elementHeight == 1`, `memory != NULL`, and `s->offset + (sy+h-1)*bytesPerRow + (sx+w)*4 <= memory->getLength()` (`0046:290-295`).
  - Actual copy: one `memcpy` of `w*4` bytes per row from `s->kernelAddress() + s->offset + (sy+y)*s->bytesPerRow + sx*4` to `fPixels + (dy+y)*fRowBytes + dx*4` (`0046:266,296-302`), i.e. no scaling, no format conversion.
  - `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0124-a5xelte-fb-pacing-metrics.patch:118-144` changes `present()` to return the byte count (`uint64_t present(...)`, `copied += w*h*4` at `0124:131-143`) for A5-only timing metrics.

## 3. Display swap and scanout

- **`SwapWait` (selector 6) is a no-op at v64.** In `externalMethod`, `case kSweetFBSwapWait:` shares the `default: break;` arm (`0046:438-440`) — no wait, no output, no flush. `0079:78-80` and `0118:251-268` preserve this; the later `0443-m30-SwapWait-handshake.patch` explicitly does **not** exist at v64 (phase1-report.md:48). Every invocation still falls through to the generic scalar-output zero fill and one-time selector log (`0046:443-458`). `SWEET_FB_SWAP_REC_SIZE` staging is only drained by the timer.
- **Timer / vsync path.** `vsyncFired(OSObject *owner, IOTimerEventSource *sender)` (`0046:176-196`): increments `fVsyncCount`, builds six `uint64_t` values `(u32 count, u32 count>>32, u32 now, u32 now>>32, 0, 0)` (`0046:180-186`), and under `fLock` calls `client->notify(SWEET_FB_NOTIFY_VSYNC, values, 6)` for every registered client (`0046:188-194`), then re-arms the 16 667 µs timer (`0046:195`).
- **Notification type 5** is `SWEET_FB_NOTIFY_VSYNC = 5` (`0046:68`); clients register a callback and refcon with selector 72, `scalarInput[0..2] = [func, refcon, type]` (`0046:425-437`), and supply a Mach port via `registerNotificationPort()` (`0046:345-358`). `notify()` sends only when `type < 8`, `fFunc[type] != 0`, and `fPort != MACH_PORT_NULL`, using `setAsyncReference64()` + `sendAsyncResult64WithOptions(..., kIOUserNotifyOptionCanDrop)` (`0046:360-373`). There is no blocking handshake.
- **Where the panel copy actually happens.** No selector named `kPresent` exists in v64 kernel source. The copy is internal: `vsyncFired()` computes `flush = fDirty && (count % fFlushTicks) == 0`, copies `fPending` into heap `rec`, clears `fDirty`, calls `fb->present(rec)`, then frees it (`0056:31-50`, with A5 timing instrumentation at `0124:72-116`). Default donor rate is `sweetfb_hz = 10` (`0056:21-30`); on M30LTE the default is 30 Hz via `a5fb_hz`, bounded to 30–60, with `fFlushTicks = (60 + hz - 1) / hz` (`0124:29-58`), so at 30 Hz every second 60 Hz vsync tick presents. `RequestPowerChange(0)` (selector 12) sets `fPowerOff` and triggers a halve-each-channel fade in `vsyncFired()` (`0079:36-60,61-80`); `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0118-a5xelte-home-hid-display-probe.patch:255-268` ignores display-off when `a5fb_keep_on=1`.
- **Console overlay and mute.** The kernel's fbcon writes text directly into the same physical scanout framebuffer (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0003-sweet-framebuffer-serial-console.patch:9-19,32-61,69-97`; M30 base at `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0403-m30lte-hardware-overrides.patch:289-345` and fbcon node lookup `0403:345-366`). The GUI is therefore overlaid by console text by default. On the first `present()`, `fConsolePaused` is set and the boot arg is checked: **on M30LTE the effective boot arg is `a5fb_noconsole`** (`0109:60-72`; the donor path is `sweetfb_noconsole` at `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0067-sweet-console-mute.patch:21-32`). It sets the global `sweet_console_muted = 1` rather than calling `PE_initialize_console(kPEDisableScreen)` (which the patch says panics by writing the late-read-only `cons_ops_index`, `0067:28-31`). `_cnputs()` still appends to the persistent log and then returns early when `sweet_console_muted && !panic_active()`, so panics still draw (`0067:34-60`; A5 log append at `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0110-a5xelte-system-bootlog.patch:227-250`). The ramoops pmsg mirror continues independently (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0406-m30-console-pmsg-mirror.patch:1-116,121-142`). Note: phase1-report.md:39 records the v64 cmdline containing `a5fb_noconsole=1 a5fb_keep_on=1`.

## 4. CoreAnimation transaction handling

**There is no kernel-side hook for `CA::Context::commit_transaction()` in the v64 patch set.** Exhaustive search of `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/` for `commit_transaction`, `CA::Context`, `CATransaction`, `CoreAnimation`, and `coreanimation` returns only:

- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0046-sweet-iosurface-iomfb.patch:10,18` — comments describing CoreAnimation as the *userland* consumer of the IOMFB/IOSurface user-client ABI;
- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0064-sweet-priv-work-interval.patch:17-24` — grants `PRIV_WORK_INTERVAL` to non-root processes so userland CoreAnimation setup does not fail; that is a MAC privilege grant, not a transaction hook.

The patch that would have added a CA-transaction diagnostic (`0460`) is one of the nine post-v64 additions absent from this tree (phase1-report.md:46-50). All commit sequencing visible to the kernel at v64 is the IOMFB selector 4/5/6 traffic and the timer-driven `present()` described in §2–§3; the kernel neither observes nor participates in a CoreAnimation transaction commit.

## 5. IRT and code-signing validation

### 0425 — XCTest class-name probe fix-up

- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0425-m30-xctest-class-probe.patch:9-32` documents the purpose: userland `+[SpringBoardUI load]` asserts unless an `XCTestConfiguration` Objective-C class exists; since a class cannot be injected from the kernel, every class-name probe literal in every already-faulted code-signed page is retargeted to `NSObject`.
- `m30_xctest_probe_fixup(void *kaddr, uint64_t page_offset)` (`0425:35-82`) scans a whole `PAGE_SIZE` for the ASCII `"XCTestConfiguration\0"` and UTF-16LE `"X\0C\0T\0...\0"` forms and overwrites **every** occurrence with `"NSObject\0"` / `"N\0S\0O\0b\0j\0e\0c\0t\0\0"`, logging each with a running counter.
- Hook: inserted immediately **after** `cs_validate_page(...)` inside `vm_page_validate_cs_mapped_slow()` (`0425:88-97`). It does not skip, disable, or weaken any signature/hash/AMFI/trust-cache check (`0425:27-31`); it mutates the already-faulted in-memory page only.
- Later refinements: `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0428-m30-xctest-chunk-path.patch:5-65` generalizes it to `m30_xctest_probe_fixup_range(kaddr, mo_offset, len)` and applies it to just-validated 4K chunks in `vm_page_validate_cs_mapped_chunk()`; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0429-m30-chunk-path-no-retrigger.patch:47-62` adds `m30_xctest_chunk_count` and deliberately does **not** retrigger the IRT scan from that chunk path.

### 0426 — `_internal_release_type` / IRT state machine

- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0426-m30-internal-release-type.patch:24-42` states the second LiveContainer bypass: set `_internal_release_type = 3` in `libsystem_darwin.dylib` so `os_variant_has_internal_content()` returns true. Only in-memory pages are modified; the file on disk is never written; the fix-up runs strictly after `cs_validate_page()`.
- State machine `M30_IRT_STATE_NEED_DSC=0 … DONE=3, FAILED=4` and diagnostic bitmask macros (`0426:43-87`). `m30_irt_read()` uses `vn_rdwr(UIO_READ, …, kauth_cred_get(), …)` (`0426:109-131`); the DSC scan is deferred to a one-shot `kernel_thread_start_priority(..., MAXPRI_KERNEL)` worker because doing vnode I/O under the object lock panicked at `load_init_program` (`0426:37-42,1111-1134`).
- `m30_irt_worker()` (`0426:282-1027`) reads the dyld shared-cache header (`mappingOffset@16`, `mappingCount@20`, `localSymbolsOffset@72`), locates the `.symbols` companion / cryptex subcaches, finds `/usr/lib/system/libsystem_darwin.dylib` in `images@448`, resolves `_internal_release_type` via its per-image nlist range, maps the vmaddr to a real cache file offset, records `m30_irt_target_vp`, `m30_irt_file_offset`, and then calls `m30_irt_patch_resident_page()` (`0426:936-942`). That helper requires `VMP_CS_VALIDATED(page, PAGE_SIZE, 0)`, wires the page, and writes `*loc = 3` through `phystokv(VM_PAGE_GET_PHYS_PAGE(page) << PAGE_SHIFT)` (`0426:133-203`).
- `m30_internal_release_fixup()` (`0426:1029-1135`) is the page-fault-side hook: it recovers the vnode from the pager backing object, patches the already-resident page when the file offset is known and the `(mount, vnode id)` matches, and otherwise starts the read-only scan worker.
- Hook sites in the same patch: after the XCTest fix-up in the slow path (`0426:1141-1180`) and in the `vm_page_validate_cs_fast()` success branch so bitmap-validated pages also get both fix-ups (`0426:1180-1200`).
- v64 refinements: `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0427-m30-irt-retrigger-gate.patch:5-42,83-158` factors `m30_irt_retrigger_after_xctest()`; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0430-m30-irt-early-dsc-gate.patch:9-31,39-73` moves scan initiation to the first genuine `dyld_v` header fault (`mo_offset == 0`) with the XCTest retrigger retained as fallback, and prevents a late XCTest patch from resetting an already-started scan; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0431-m30-irt-retryable-early-scan.patch:3-73,253-282` adds `M30_IRT_MAX_EARLY_ATTEMPTS = 4` and `m30_irt_mark_failure()` so an early DSC-header scan failure is retryable rather than terminal.

### 0432 / 0433 / 0434 (and 0436) — 16K code-directory block validation

- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0413-m30-accept-16k-code-directory.patch:12-28` allows `cd->pageSize == PAGE_SHIFT_16K` on a 4K kernel; hashing remains at the CD's native 16K granularity.
- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0416-m30-skip-16k-cs-page-validate.patch:12-31` first made such blobs `continue` (unvalidated, untinted); `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0418-m30-validate-16k-cs-block.patch:4-115,126-222` replaces that with a real 16K-block hash: `cs_validate_page()` gains a `data_size` argument, gathers four resident 4K pages via `phystokv()`, and passes `vsize = CS_16K_BLOCK_SIZE (0x4000)`; secure fallback is one mapped 4K page, which fails closed.
- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0432-m30-cs-16k-block-readback.patch:8-36` records the motivation explicitly: on the first fault only one of the four pages is resident, validation was skipped, and **stock `cs_invalid_page()` stripped `CS_VALID` from SpringBoard** (the patch cites the v45 pstore record). It adds `m30_cs_block_reads/read_fail/block_validated` counters and heartbeat fields (`0432:37-76`). When all four pages are resident it copies their physical bytes (`0432:104-121`); otherwise it drops the object lock and does `vn_rdwr(UIO_READ, vnode, readbuf, 0x4000, block_mo, UIO_SYSSPACE, IO_NOCACHE, kauth_cred_get(), &resid, NULL)`, re-locks, overlays the real bytes of every still-resident page (including `kaddr` for the faulting page), then calls `cs_validate_page` with the whole block (`0432:122-220`). Failure keeps the secure single-page fallback (`0432:202-208`) so existing policy applies.
- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0433-m30-cs-16k-nowait-pager-recheck.patch:4-104` changes the readback buffer to `kalloc_data(..., Z_NOWAIT)` (allocation happens with the object lock held) and tightens acceptance to `object->pager == pager`.
- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0434-m30-cs-16k-no-busy-upl.patch:4-134` avoids handing the busy faulting page to a UBC UPL: per-4K-slot `need_read[]`, only absent slots are fetched from the vnode, resident slots are copied through `phystokv()` after re-locking; at this revision busy/cleaning peers abort the readback.
- `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0436-m30-cs-busy-peer-overlay.patch:4-111` relaxes that last restriction: busy/cleaning peers are copied physically (never UPL-ed), adds `m30_cs_fail_alloc/io/pager` counters, and keeps the full-hash fail-closed property. `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0437-m30-durable-crash-report.patch:28` replays these counters in the durable crash heartbeat.
- Exec-side counterparts: `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0422-m30-loader-16k-initial-page.patch:4-57` reads the whole hash block in `mach_loader.c` so the initial-page check does not clear `CS_VALID`/`CS_SIGNED`/`CS_PLATFORM_BINARY`; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0424-m30-loader-fullpage-hash.patch:4-20` hashes a full page rather than only `cmds_size` for the same reason.
- Related trust flags: `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0036-sweet-amfi-cs-signed.patch:8-28` sets `CS_SIGNED` in the validated-signature MAC hook; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0419-m30-amfi-platform-binaries.patch:8-25` sets `CS_PLATFORM_BINARY` for validated signatures (no trust cache available); `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0035-sweet-amfi-entitlements-platform-binaries.patch:18-47,114-120` parses the already-hash-checked XML entitlements blob.

**Can these paths strip or restore `CS_VALID` on SpringBoard/backboardd pages?**

- **No code in these patches writes a process's `p_csflags`, calls `cs_invalid_page()`, or directly sets/clears `CS_VALID`.** There is no "restore CS_VALID" operation.
- The effect on `CS_VALID` is **indirect and policy-preserving**: by supplying the full 16K hash block to the stock `cs_validate_page()`/`cs_validate_hash()` path, `0432`–`0436` prevent the stock `cs_invalid_page()` policy from *stripping* `CS_VALID` because of a validation skip (the motivating observation is recorded in `0432:9-16,122-129`). If readback fails, the fallback deliberately leaves the page unvalidated and the unmodified kernel policy decides (`0418:203-208`, `0432:202-208`), so stripping by stock code remains possible.
- `0425`/`0426` **do mutate already-validated in-memory bytes after validation** (class-name literals and `_internal_release_type`), while leaving the page's validation bits set and never writing the backing vnode (`0425:27-31`, `0426:24-42,133-203`). They neither clear nor re-set `VMP_CS_VALIDATED`, and they do not touch backboardd/SpringBoard process flags. `m30_irt_patch_resident_page()` explicitly refuses a page that is not already `VMP_CS_VALIDATED` (`0426:176-182`). No claim is made here about how closed userland code reacts to those post-validation byte changes.

## 6. SpringBoard/backboardd startup: what the kernel does and does not control

**What the kernel provides (all source-backed):**

- Root filesystem: `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0103-a5xelte-ramdisk-root-without-iostorage.patch:1-31` disables `IOStorageFamily` assertions/`setRootMedia` for the board; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0104-a5xelte-emmc-gpt-probe.patch:13-80` adds `bsd/dev/a5xelte_emmc.c`, exposing only selected GPT `SYSTEM`/`USERDATA` partitions as BSD disks (read-only in the original bring-up path); `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0403-m30lte-hardware-overrides.patch:17-39` retargets the eMMC node/PA to `m30lte-emmc`/`0x13500000`; `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0105-a5xelte-unsealed-hfs-root.patch:5-18` continues booting when `FSIOC_KERNEL_ROOTAUTH` fails. `IOFindBSDRoot()` and `bsd_init()` stage markers are diagnostics only (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0407-m30-root-stage-markers.patch:4-58`, `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0409-m30-bsd-init-markers.patch:4-45`).
- MAC/entitlement infrastructure: AMFI policy is registered early in `kernel_bootstrap` before `machine_lockdown()` (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0412-m30-amfi-policy-early-register.patch:15-33`); parsed entitlements come from the signature's XML blob (`0035:114-120`); permissive "Sandbox" policy shim returns 0 for most operations (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0050-sweet-sandbox-policy.patch:9-68`); `PRIV_WORK_INTERVAL` is granted (`0064:17-59`); `pid_hibernate` is kept instead of `nosys` (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0070-sweet-pid-hibernate.patch:18-37`, extended to A5XELTE at `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0118-a5xelte-home-hid-display-probe.patch:226-247`).
- IOKit presence shims: `AppleMobileFileIntegrity` IOService answers the closed `launchd_cache_loader` selector-6 trust query positively for already-validated signatures (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0415-m30-amfi-ioservice-standin.patch:5-23,74-109`); `IOCoreSurfaceRoot` and `AppleCLCD` services are published through `gIOKernelConfigTables` (`0046:1434-1452`, `0109:78-98`, `9999e:32-42`).
- HID event production: `IOHIDEventService::dispatchEvent()` sets a sender id and invokes each registered client action (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0058-sweet-hid-event-services.patch:20862-20880`); `SweetHIDButtons::key()` sends `IOHIDEvent::keyboardEvent` (`0058:21046-21057`); `SweetHIDTouch::touch()` builds a digitizer collection with finger children, normalized 0..1 coordinates, and dispatches it (`0058:21092-21174`); `sweet_hid_key()` / `sweet_hid_touch()` are the C entry points (`0058:21176-21196`). M30 key GPIO polling is in `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0403-m30lte-hardware-overrides.patch:40-122`; native touch packets are converted to `sweet_hid_touch()` in `/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0123-a5xelte-complete-touch-path.patch:298-348`. HID geometry is 1080×1920 for the A5XELTE/M30 branch (`0118:269-298`), whereas the framebuffer is 1080×2340 — a source-level discrepancy worth noting, not a claim about runtime behavior.
- Diagnostics only (not launch control): `/dev/null` tee for named processes (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0048-sweet-devnull-tee.patch:9-45,50-69`), bounded stderr capture for `SpringBoard`/`backboardd` (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0441-m30-stderr-capture.patch:34-76`), IOKit trace, process sampler and crash scans (`0049`, `0053`, `0054`, `0435`, `0440`).

**What is NOT in kernel source at v64:**

- No patch launches `launchd`, `SpringBoard`, or `backboardd`. Process launch is userland `launchd`/`launchd_cache_loader` behavior. Every kernel-side mention of those process names found by search is a diagnostic (crash log, sampler, stderr capture, `/dev/null` tee, IOKit trace), an entitlement/platform shim, or the DSC/XCTest compatibility work — never a `kernel_thread_start` of SpringBoard/backboardd or a `posix_spawn`/exec of them.
- No kernel code implements `CA::Context::commit_transaction()` handling (§4), UIKit status-bar/layout decisions, backboardd's compositing policy, or IOSurface.framework's client-side caching policy.
- No kernel code supplies a real AMFI trust cache (`/home/tejas/Projects/m30lte-ios/xnu/patches-minimal/0015-sweet-unavailable-trust-cache-runtime.patch` and the comments in `0035`/`0415`/`0419`); entitlement *values* still come from the binaries' own signed blobs.
- Kernel `IOKit` publishes matching services and nubs; it does not itself perform the userland `IOServiceMatching("IOMobileFramebuffer")` enumeration or decide which surfaces a compositor submits.

## Reproducibility

All commands were read-only, run from `/home/tejas/Projects/m30lte-ios`:

```sh
# Baseline and patch inventory
git log -1 --format='%H %s'
git status --short -- xnu/patches-minimal
git diff --stat 49e8e046 -- xnu | tail -5
find xnu/patches-minimal -maxdepth 1 -name '*.patch' | wc -l   # 163
find xnu/patches-minimal -maxdepth 1 -name '*.sh'    | wc -l   # 3
ls xnu/patches-minimal/ | sort

# Confirm the nine post-v64 patches are absent
for n in 0442 0443 0444 0445 0451 0453 0454 0455 0460; do
  ls xnu/patches-minimal/${n}-* 2>/dev/null || echo "absent: $n"
done

# Read the v64 versions straight from the commit and from the working tree
git show 49e8e046:xnu/patches-minimal/0046-sweet-iosurface-iomfb.patch | sed -n '1,40p'
git show 49e8e046:.github/workflows/xnu.yml | grep -n 'patches-minimal'
nl -ba xnu/patches-minimal/0046-sweet-iosurface-iomfb.patch | sed -n '53,71p;132,196p;227,305p;377,458p'
nl -ba xnu/patches-minimal/0056-sweet-fb-throttled-present.patch
nl -ba xnu/patches-minimal/0061-sweet-iphone-x-display-size.patch
nl -ba xnu/patches-minimal/0067-sweet-console-mute.patch
nl -ba xnu/patches-minimal/0068-sweet-surface-lookup-cached.patch
nl -ba xnu/patches-minimal/0079-sweet-display-power.patch
nl -ba xnu/patches-minimal/0109-a5xelte-decon-iosurface-bridge.patch
nl -ba xnu/patches-minimal/0118-a5xelte-home-hid-display-probe.patch
nl -ba xnu/patches-minimal/0124-a5xelte-fb-pacing-metrics.patch
nl -ba xnu/patches-minimal/0400-m30lte-board-target.patch | sed -n '195,201p'
nl -ba xnu/patches-minimal/0403-m30lte-hardware-overrides.patch | sed -n '136,178p;366,431p'
nl -ba xnu/patches-minimal/9999e-m30-platform-expert-match.patch

# CoreAnimation absence check (no hits in the v64 patch set)
grep -rniE 'commit_transaction|CA::Context|CATransaction|coreanimation' xnu/patches-minimal/

# IRT / code-signing chain
for f in 0413 0416 0418 0422 0424 0425 0426 0427 0428 0429 0430 0431 0432 0433 0434 0436; do
  ls xnu/patches-minimal/${f}-*.patch
done
nl -ba xnu/patches-minimal/0425-m30-xctest-class-probe.patch
nl -ba xnu/patches-minimal/0426-m30-internal-release-type.patch | sed -n '1,210p;1029,1201p'
nl -ba xnu/patches-minimal/0432-m30-cs-16k-block-readback.patch
nl -ba xnu/patches-minimal/0433-m30-cs-16k-nowait-pager-recheck.patch
nl -ba xnu/patches-minimal/0434-m30-cs-16k-no-busy-upl.patch
nl -ba xnu/patches-minimal/0436-m30-cs-busy-peer-overlay.patch

# Console / stderr / startup
nl -ba xnu/patches-minimal/0003-sweet-framebuffer-serial-console.patch
nl -ba xnu/patches-minimal/0012-sweet-keep-debug-console-after-ttbr0.patch
nl -ba xnu/patches-minimal/0406-m30-console-pmsg-mirror.patch
nl -ba xnu/patches-minimal/0412-m30-amfi-policy-early-register.patch
nl -ba xnu/patches-minimal/0415-m30-amfi-ioservice-standin.patch
nl -ba xnu/patches-minimal/0441-m30-stderr-capture.patch

# Process-name inventory (shows SpringBoard/backboardd only in diagnostics/shims)
grep -rnE 'SpringBoard|backboardd|launchd' xnu/patches-minimal/
```

## Closing statement

This is a static source audit of the v64 patch set only. It establishes what kernel code exists and what it does; it does **not** establish that the SpringBoard lock screen rendered, that any swap was accepted at runtime, or that any userland process reached a particular state. No patches are proposed, and no source or device state was changed.
