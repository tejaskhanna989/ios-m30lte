# v71 report: SpringBoard XPC repair + graphics feasibility

Baseline: new-main a3395f78. Hardware verified Exynos 7904 (6x A53 + 2x A73).
No device operations. PROVEN vs HYPOTHESIS is marked throughout.

## WS1/2 - XPC call chain (PROVEN from extracted BackBoardServices/FrontBoard)

Chain:
- FrontBoard `-[FBSystemShell _initWithOptions:]` creates
  `BKSSystemShellService` with a configurator (waitForDataMigration,
  idleSleepInterval, watchdog ping), then `_startSystemShellService` ->
  `[systemShellService start]`.
- BackBoardServices `-[BKSSystemShellService initWithConfigurator:]` ->
  `_activateServerConnectionWithIdleSleepInterval:`:
  `endpointForMachName:@"com.apple.backboard.system-app-server" service:@"Shell"`.
  If the endpoint is nil it logs "cannot get endpoint for mach service" and
  returns; otherwise it builds a BSServiceConnection, configures (interface
  `Shell`, client context keys bundleID/bundlePath/jobLabel/idleInterval/
  watchdogType), activates, takes `remoteTarget`, and calls
  `BKSDisplayServicesStart`.
- `-[BKSSystemShellService _checkIn]` sends
  `checkInAndWaitForDataMigration:completionBlock:` synchronously and waits on
  a semaphore -> this is the sync-reply wait that parks SpringBoard.

Names:
- Mach service: `com.apple.backboard.system-app-server`
- BSService domain/service: `BKSSystemShell` / `Shell` (control: `Control`)
- Protocols: BKSSystemShellServerInterface, ...ClientInterface,
  ...ServiceConfiguration, ...ControlServerInterface/ClientInterface

Receiver (INFERRED from the namespace and daemon naming, not from a plist):
backboardd, launchd job `com.apple.backboardd`, `/usr/libexec/backboardd`.

State (OBSERVED from pstore): backboardd[57] and SpringBoard[27] are alive
across samples, no CRASH/STR; backboardd t0 is in the QuartzCore
CAMetalContextCreate path. Best-supported: PRESENT BUT NOT REPLYING because
the server is occupied in display init. SpringBoard's exact receive port was
unproven in v69.

## WS2 - service-side repair status

No fix was implemented. The service-side root cause candidate is backboardd's
non-completing CAWindowServer/Metal initialization (WS5). Changing backboardd
or fabricating replies is prohibited. The error-path requirement ("return an
error rather than hang") is also in closed userspace; no seam was found.

## WS3 - IPC diagnostics (IMPLEMENTED)

v69 read `thread->ith_receiver_name`, which is only filled at message
selection (ipc_mqueue_select_on_thread_locked), so it was 0. Patch 0446 now
walks `thread->waitq` + `waitq_type`: for `WQT_PORT`, `ip_from_waitq` yields
the port and prints `ip_receiver_name`, `imq_msgcount` and the owning pid
(via `task_get_proc_raw`); other waitq types print `wq type N` and are never
converted. Bounded, no payload. Test: tools/test_m30_v69_ipc_diag.py PASS.
This will name SpringBoard's receive port on the next authorized boot.

## WS4 - LaunchServices (evidence)

- v68 lsd t0: CSStore GC during bundle registration; second sample in
  CSStore Writer sync via fcntl. Disassembly of the fcntl frame shows
  `w1 = 0x33` = F_FULLFSYNC: a full CSStore disk flush, not a lock.
- v69 lsd t0: mach_msg receive, then `_LSDServiceStartAllServices` once-block
  resuming LS XPC connections. lsd does not crash in either boot.
- Seeding completion is UNPROVEN: no setSeeded:/setSeedingComplete:/
  _LSSaveImmediately PCs were sampled. Caveat: userspace markers cannot appear
  in pstore (kernel console only), so absence is not evidence of absence.
- Structural dependency (PROVEN from cache disassembly):
  `_LSContextInitCommon` -> `_LSCopyServerStore`; when the store reports
  seeding it opens LSDatabaseBlockingFetchInterface and sends a synchronous
  fetch (2 s dispatch timeout), and lsd's completion handler runs
  `_LSServer_RebuildApplicationDatabases` before replying. The 2026-12-19
  capture (SpringBoard 39/40 samples in os_unfair_lock inside
  _LSContextInitCommon) is the in-practice evidence.

## WS5 - Graphics feasibility (VERDICT: NO supported path)

- `CA::OGL::SWContext` is a real 2D rasteriser able to compose directly into
  the WindowServer IOSurface (formats BGRA/ARGB/30A8/L565), i.e. the CPU
  compositor exists and can target the M30 surface.
- Selection: `EAGLServer::renderer()` tries Metal first; on failure it may try
  GLES (gated by `CA_ENABLE_OGL`), else returns null and `Server::render_update`
  uses `sw_renderer()`. So software is only a LAST-RESORT fallback.
- `CAMetalContextCreate`'s block waits on an IOAcceleratorES token with a
  bounded loop (~30 s of 100 ms sleeps), not forever (v70's "forever" is
  corrected here; repeated samples may span repeated invocations).
- No defaults key, environment variable, CAWindowServer option or renderer
  flag selects software. `CA_ENABLE_OGL=0` only removes the GLES retry after
  Metal fails. The software WindowServer path logs "Software renderer!
  Simulating crash!" i.e. a debug fallback.
- No replaceable framework component was found; the backend is chosen by
  closed C++ vtable construction. Providing a fake MTLDevice is excluded.

## CI and artifact

Kernel patch 0446 (rewritten) changes the kernel payload; CI pipeline was
started. Final CI result, artifact size and SHA-256 are recorded in NOTES.md
once the background run completes. The BOOT image is NOT flashed.

## Remaining limitations

- backboardd Metal/CAWindowServer init cannot complete without a supported
  software backend (WS5 verdict NO).
- SpringBoard's exact receive port/service will be visible only with 0446 on
  a future boot.
- LaunchServices seeding completion is unproven; SpringBoard's LS blocking
  fetch depends on it.
- Lockscreen success is NOT claimed.
