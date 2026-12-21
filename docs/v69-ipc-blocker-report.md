# v69 IPC blocker report

Baseline: v68 commit 5f4b3524 + preserved pstore
`validation/physical-boot-test/20261221-v68-uitest` (SHA 67e9fc84..., kept intact).
Hardware verified Exynos 7904 (6x A53 + 2x A73). No device operations.

## Identified blocker (from symbolicated evidence)

1. backboardd's display server init never completes. Across v66 raw, v66
   raw2-longer and v68 the identical QuartzCore PC (unslid 0x18853e6d4,
   `___CAMetalContextCreate_block_invoke + 220`) is reached from
   `+[CAWindowServer serverWithOptions:] -> shared_server_init ->
   -[CAWindowServer _detectDisplays] -> CA::WindowServer::AppleDisplay::
   new_server() -> EAGLServer::EAGLServer -> EAGLServer::renderer() ->
   CAMetalContextCreate`, and the thread sits in `usleep`
   (`___semwait_signal`). Same retry point in every capture: Metal context
   creation is retrying instead of succeeding (no functional GPU/Metal
   device on this port).
2. SpringBoard is parked in `_mach_msg2_trap + 8`
   (`mach_msg -> mach_msg_overwrite -> mach_msg2_internal`), v68 waits 6.
   This is a run-loop-style receive wait; the receive port is not in the
   stack.
3. Independent LaunchServices wait: after longer sampling SpringBoard was
   seen in `_LSContextInitCommon` while lsd seeded; v68 lsd is alive
   (`CSStore2::Store::enumerateUnits`, `___fcntl`, waits 4->2).
4. v66 raw is a different, earlier failure: SpringBoard aborting in
   `+[SpringBoardUI load]` (objc_exception_throw -> terminate -> abort).

## Regression of the blocker

The recurring gate is backboardd Metal/CAWindowServer init, not SpringBoard's
IPC wait itself. SpringBoard waiting is consistent with display/UI services
not being published, but the stack does not prove a direct dependency.

## Instrumentation added (patch 0446)

`osfmk/kern/exception.c` sampler: for every waiting thread it now prints the
receive port name and queued message count (` rcv 0x%x q %u`) resolved via
`ipc_entry_lookup(task->itk_space, thread->ith_receiver_name)`, only for
active port entries. No payload is read or printed and the line stays within
the existing cap. This names the port SpringBoard blocks on in the next
authorized boot.

Regression: `tools/test_m30_v69_ipc_diag.py` (PASS).

## Remaining blockers (explicit)

- CAMetalContextCreate retry in backboardd: needs a real GPU/Metal fallback
  decision; no evidence-backed kernel-side fix yet, and substituting a fake
  renderer is prohibited.
- SpringBoard receive port identity: requires a v69 boot with 0446 (and a
  preserved pstore) to name the service.
- LaunchServices seeding outcome: needs a preserved pstore after seeding.

Lockscreen success is NOT claimed; it requires hardware verification.
