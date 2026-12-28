# PROJECT_STATUS

**Status: PAUSED**

Active development paused. This file is the handoff point for resuming safely.

## Project goal
- Bring up **iOS 16.7.16 on Samsung Galaxy M30 (SM-M305F, `m30lte`)**.
- Current display strategy (unchanged): reuse proven S-Boot/DECON framebuffer handover (`0xEC000000`, 1080x2340, stride 4320, XRGB8888) via a minimal CPU-presented IOMFB/IOSurface path. No full display-driver port, no GPU acceleration.

## Hard constraints (do not violate)
- Work on `new-main` in `~/Projects/iOS-M30LTE/`.
- **Never write** USERDATA, SYSTEM, RECOVERY, PIT, bootloader, BL, or S-Boot.
- **BOOT (p12) only**, and only with explicit user authorization; verify artifact SHA-256 before flashing.
- No speculative selector/property/mode/VSync/DSI/register fixes. No XNU-version/timer/ISR behavior changes.
- Preserve unrelated local dirty/untracked files and existing stashes.
- Do not rewrite Git history / do not force-push.

## Last known-good recovery baseline (0460)
- Commit: `e7168a91` (`m30: add cnputs-stage breadcrumb for IOLog hang diagnosis (0460)`)
- CI: https://github.com/tejaskhanna989/ios-m30lte/actions/runs/52260495568 (M30 BOOT success)
- BOOT artifact: `ios-boot.img` SHA-256 `2071bd123f672d35c7f67c4c96eb6c9250bbb1a5ebbc7d3911feb49950653943` (16,334,848 B)
- Use 0460 as control/recovery baseline.

## What was proven
- FB handover proven (`sweetfb_testpattern=1` => 8 RGB bars). (`400ba093`, BOOT `0cbb0da1...`)
- Canvas EDT fix: IOMFB `getEDTProperty` expects 4-byte LE OSData for `canvas-width`/`canvas-height` (not OSNumber). (`eb3a4b8`)
- 0460 reached iOS userland/IOMFB and entered `AppleCLCD::present()`.

## 0460–0463b investigation (console-before IOLog hang)

### 0460 (baseline, e7168a91)
- CI: https://github.com/tejaskhanna989/ios-m30lte/actions/runs/52260495568
- BOOT SHA-256: `2071bd123f672d35c7f67c4c96eb6c9250bbb1a5ebbc7d3911feb49950653943`
- Pstore (`~/tmp/pmsg-0460`): `present enter swapid=1` + `present console-before` logged; `present_stage 0`; no console-after/loop/exit. `cnputs stage 4` for prior calls; pstore append happened. Hang: inside console-before `IOLog()` before return (after `sweet_log_append`).

### 0461 (REJECTED)
- Commit: `3fb458eb` (set `sweet_console_muted` in `start()` when `sweetfb_noconsole`).
- CI: https://github.com/tejaskhanna989/ios-m30lte/actions/runs/52266660874 (build success)
- BOOT SHA-256: `6a78c1b59c2c9dbc569bef8b3624cfa85b8ea3269e3122c5cd74ae40e4c0f5bb`
- Result: **rejected**. Early boot regressed (stuck at “Copyright 19XX”, no XNU/iOS). No usable pstore (TWRP overwrote). Do not reintroduce early `sweet_console_muted` in `start()`.
- Revert: `cd715699` restored 0460 baseline code path.

### 0462 (did NOT resolve hang)
- Commit: `9a234ed4` (`m30: bound UART putc wait to prevent console hang (0462)`)
- CI: https://github.com/tejaskhanna989/ios-m30lte/actions/runs/52282218461 (success)
- BOOT SHA-256: `0c99165b5955711999e7701e474a1b9a64c31c07593f87b4d50809a3ed732714` (16,334,848 B)
- Change: bounded 5ms timeout in `uart_putc_options_()` for not-ready backends (skip/drop on timeout, continue next backend). No `sweet_console_muted`/`start()` change.
- Runtime (`~/tmp/pmsg-0462b`): **same hang symptom** as 0460 (`present enter` + `console-before`, no console-after/stage 1/2/3). 0462 did not fix it.
- Root-cause finding: timeout only triggers after `transmit_ready()` returns false; it cannot help if `transmit_ready()` MMIO read itself does not return. Disasm confirmed 0462 code present in kernel. On M30 gPESF order is samsung/apple UART (`uart-1,samsung`, `apple_serial_functions`) first, then fbcon. First MMIO read is `apple_uart_transmit_ready()` (`ufstat.tx_fifo_full`).

### 0463 / 0463b diagnostic (checkpoint window missed)
- Commit: `58e61b40` (`m30: add UART path pstore checkpoints (0463 diag)`)
- CI: https://github.com/tejaskhanna989/ios-m30lte/actions/runs/52296149494 (success)
- BOOT SHA-256: `f7e26ec07b958abee8900b524449ebf04cc3b90747820885271d8db0e1af950d` (16,334,848 B)
- Intent: bounded direct `m30_pmsg_emit()` checkpoints around `transmit_ready`/`enable_irq`/`transmit_data`/next-backend.
- Result: **inconclusive**. Pstore (`~/tmp/pmsg-0463`, `~/tmp/pmsg-0463b`) showed no `CK p=` markers. 0463b still showed same console-before hang. Cause: global 128-event budget was consumed by early boot console output before present; markers overwritten/not in window.
- 0463 pstore also captured unrelated userspace panic: `unexpected exec of non-platform binary: /usr/libexec/lsd` (not caused by 0463).

## Current leading hypothesis (NOT conclusively proven)
- Samsung/apple UART MMIO readiness access (`apple_uart_transmit_ready()`, first gPESF backend) blocks before the 0462 timeout path can run, likely due UART register block being inaccessible/clock-gated at that point.
- Evidence supports this as leading hypothesis (path/disasm/pstore), but **no runtime checkpoint discriminator has proven it yet**.

## Next engineering step (when resumed)
1. Replace 0463 per-event pmsg emission with a **bounded static RAM checkpoint ring** (last N events) plus a periodic/snapshot dump into pmsg (or gate emission to the present/console-before window, e.g. only after `sweet_cnputs_count`/present-entry threshold). Must not use IOLog/serial/alloc/locks in hot path.
2. Keep discriminator: `B` (before transmit_ready) present, `A` absent => MMIO-read hang. Then `E/e/T/t/N` as needed.
3. CI only. No speculative fix before discriminator evidence.
4. If MMIO-read hang is proven, design a safe skip/probe guard for the unavailable backend that does **not** regress boot (do not reintroduce 0461 global mute in start).

## Blockers
- No successful native iOS lockscreen/SpringBoard display.
- Console-before IOLog hang unresolved.
- 0463b checkpoint evidence missing (instrumentation window/budget issue).
- No runtime proof yet for MMIO-read hypothesis.

## Exact commits / refs
- `58e61b40` 0463 diag checkpoints (CI 52296149494, BOOT `f7e26ec0...`)
- `9a234ed4` 0462 UART timeout (CI 52282218461, BOOT `0c99165b...`) — did not fix hang
- `cd715699` revert 0461 (restore 0460 baseline)
- `3fb458eb` 0461 rejected (CI 52266660874, BOOT `6a78c1b5...`) — early-boot regression
- `e7168a91` 0460 baseline (CI 52260495568, BOOT `2071bd12...`) — last known-good recovery baseline
- `4a48f3e0` 0469 selector/path diag (CI 52254208368, BOOT `d3d514cb...`)
- `75769eb9` 0458 present-stage breadcrumbs (CI 52246119677, BOOT `dba221bc...`)

## Safe resume instructions
1. `cd ~/Projects/iOS-M30LTE && git status` — preserve unrelated dirty/untracked files.
2. Read this file and `handoffs/0460-debug-handoff.md` / recent pstore captures.
3. Use 0460 as recovery baseline; do not build on 0461.
4. Do not flash without explicit authorization; BOOT (p12) only; verify SHA-256.
5. Never write USERDATA/SYSTEM/RECOVERY/PIT/bootloader/BL/S-Boot.
6. Capture pstore before TWRP overwrites it; keep raw `.pmsg` + decoded logs.

## Local artifacts / pstore (not committed)
- `~/tmp/pmsg-0459/pmsg-ramoops-0.raw` (0460/0459 window), `~/tmp/pmsg-0460/pmsg-ramoops-0.raw` (0460), `~/tmp/pmsg-0462b/pmsg-ramoops-0.raw` (0462), `~/tmp/pmsg-0463b/pmsg-ramoops-0.raw` (0463b).
- BOOT images under `~/tmp/m30-0460/`, `~/tmp/m30-0461/`, `~/tmp/m30-0462/`, `~/tmp/m30-0463/`.
