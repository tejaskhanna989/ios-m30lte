# v70 software-rendering bring-up report

Baseline: new-main bb184fd1. Hardware verified Exynos 7904 (6x A53 + 2x A73).
No device operations. No Metal backend, no fake GPU objects.

## 1. The CAMetalContextCreate retry path (traced)

From symbolicated pstore (v66 raw, v66 raw2, v68):

```
+[CAWindowServer serverWithOptions:]
  shared_server_init(void*)
    -[CAWindowServer _detectDisplays]
      CA::WindowServer::AppleDisplay::new_server()
        CA::WindowServer::EAGLServer::EAGLServer(IOMFBDisplay*, __CFString const*)
          CA::WindowServer::EAGLServer::renderer()
            CAMetalContextCreate
              ___CAMetalContextCreate_block_invoke + 220
                _usleep -> _nanosleep -> ___semwait_signal   (retry forever)
```

The identical QuartzCore PC (unslid 0x18853e6d4) recurs in every capture, so
this is the one recurring non-idle userspace stall. Callers/interface required:
a Metal device (`MTLDevice`) and a command queue from
`CAMetalContextCreate`; EAGLServer is the display server used by
CAWindowServer.

## 2. Repo graphics code audited

- `iokit/Kernel/arm/SweetFramebuffer.{cpp,h}`: IOFramebuffer implementation,
  surface create (1080x2340 BGRA, bpr 4352), externalMethod selectors,
  frame commit/swap/complete tracking, power change.
- Kernel patches: 0003 (framebuffer serial console), 0046 (IOSurface<->
  IOMobileFramebuffer), 0056 (throttled present), 0068 (surface lookup cached),
  0079 (display power), 0109 (decon IOSurface bridge), 0435 (SpringBoard
  visibility), 0437 (durable crash report), 0441 (stderr capture).
- Evidence from v68/v69: backboardd creates a surface (id 2, 1080x2340,
  BGRA, 10,186,752 B -> 0x0) and FB selects return 0x0; `SWEET FB: display on`.
  So the M30 framebuffer/DECON path and IOSurface plumbing are working.

## 3. Software renderer: what genuinely exists

Extracted QuartzCore (20H392, /tmp only) contains a real CPU render path:

- `_kCARenderSoftwareCallbacks`, `_kCARenderSoftwareCallbacksRef`,
  `_CARenderSoftwareSetDestination`, `SoftwareCallbacks`
- `-[CAWindowServerDisplay beginExternalUpdate:usingSoftwareRenderer:]`
- `"%s compressed texture not supported on this device, falling back to software"`
- `"CoreAnimation: %d by %d image is too large for software renderer, ignoring"`
- `"CoreAnimation: Software renderer! Simulating crash!"`

The first group is the CARenderer software backend; the WindowServerDisplay
selector takes an explicit `usingSoftwareRenderer:` flag. The last string
indicates the software renderer is treated as a debug/crash path, not a
supported WindowServer configuration.

## 4. Integration boundary and verdict

- Boundary: the CPU composition path would have to be selected inside
  CAWindowServer's display-server creation (EAGLServer) instead of a Metal
  context. QuartzCore offers `usingSoftwareRenderer:` to a display's external
  update, but there is no exposed switch to make EAGLServer/CAWindowServer
  itself choose the software callbacks; that decision lives in the closed
  QuartzCore implementation.
- No compatible open CPU implementation for CAWindowServer exists in this
  repo or in the pinned userspace. Implementing one would mean replacing
  QuartzCore's render backend inside a signed dyld-cache binary - not a
  supported alternative and not something this project can do without a
  donor.
- Therefore, returning success or a fake object from CAMetalContextCreate is
  explicitly rejected: the software callbacks are not wired to the
  WindowServer display pipeline, so success would silently break
  composition (and violate the no-fake-GPU constraint).
- Unsupported operations that remain: Metal device/context creation,
  command-queue submission, EAGLServer renderer creation, GPU-backed
  IOSurface composition. CPU rendering is available only for CARenderer-style
  clients, not for the WindowServer.

## 5. What was implemented

No renderer was fabricated. This round:
- traced and documented the exact retry path and the software-renderer
  boundary with binary evidence,
- confirmed the M30 framebuffer/surface path works,
- added the existing host regression tests to the CI plan job
  (`.github/workflows/m30-boot.yml`).

## 6. Diagnostics

Existing: `SWEET FB: display on`, surface create lines, SMP sampler with
receive-port attempt (0446), STR attribution trailer (0443), IRT heartbeat
counters. These show surfaces are created and frames reach the framebuffer,
while the WindowServer Metal context never completes.

## 7. Remaining independent blockers

- SpringBoard IPC: parked in mach_msg after BKSSystemShellService /
  FBSystemShell synchronous XPC sends; the receive port is still unnamed
  (0446 read ith_receiver_name as 0 at sample time). WS4 subagent was
  cancelled; no new evidence this round.
- LaunchServices: lsd is progressing (v68 CSStore GC/sync in registration;
  v69 reaches _LSDServiceStartAllServices and resumes LS XPC connections,
  waits 8->2). `_LSContextInitCommon` does not appear in v68/v69 stacks and
  no setSeeded:/_LSSaveImmediately record is present, so seeding completion is
  unproven. The only client-side evidence remains the 2026-12-19 capture where
  SpringBoard waited 20 min on an os_unfair_lock inside _LSContextInitCommon.

Lockscreen success is NOT claimed; it requires a physical boot with
preserved evidence.
