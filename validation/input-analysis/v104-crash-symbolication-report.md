# v104 — exact symbolication of surviving reproduction crashes

CI-only. No device access, writes, boot changes or kernel patches.

## Verification and provenance

CI run `46468074895`, artifact `v104-crash-symbolication`. Pinned release
`ios-root-20H392-44905109656`; companion and main cache UUID both
`51ccba451fc23f19aed047050bdf009a`. Companion SHA-256
`e763b0eadab7aaa283e3075fc4ebcd9e824d35c834101e4dd99554265126b308` (592,101,376 B,
8,705,811 symbols); main cache SHA-256
`76874e8375252ee643011ff8063f0cce12355f05cf5f9897a34e5679667a65aa`. Both match
the pinned v90/v91 artifacts; hash and UUID gates PASS.

Tool hashes: `symbolicate_dyld.py`
`c57ab0e0479fb1c086193120c2638ee35a0a96b90483e7a5cc40663f6f4db968`,
`symbolicate_crash_addresses.py`
`a76b1c2db6638919fc2e89a7a3175e1ed1d6ffa773cffefe3743c9f1184cedbe`.
Targets file SHA-256 `71a6c37b31390e1b7e1bd20c26d376460dd91f722d27af908eff59f7b71fb38f`.

Source pstore SHA-256 `076d7f125594c061f607b4713f94aa722e607e523a7401ef5f98a04f9cc950ca`;
decoded backtraces SHA-256 `21c423849d115467b2ce4c687968558db8a145e2f1a8ed5f36e273ab9a3db45c`.
Symbolication JSON SHA-256 `523772af0307f147c055bdf07d97cda4e2f4a793fae7d76c0a51cef4b84cca05`.

## Slide verification

Reported slide `0x2f778000`. Subtracting it places every shared-cache frame in a
pinned subcache mapping, and the dispatch frames match the independent v91
symbol table exactly: unslid `0x18db98780` = `__dispatch_client_callout+16`
(v91 base `0x18db98770`), unslid `0x18db3964c` = `__dispatch_once_callout+28`
(v91 base `0x18db39630`). The slide is therefore verified. Main-executable
frames (`0xd1...`, `0x10...` raw minus slide) are outside the shared cache and
remain unresolved by this companion.

## Resolved frames

| crash | frame | resolution | confidence |
|---|---|---|---|
| identityservices[53]/[116] | PC/LR raw `0x1bd8c6b7c` -> unslid `0x18e14eb7c` | nearest lower `_objc_msgSend$zoneName+52124`; next symbol `0x18e3c75c8` (~178 KB gap) | **unresolved** — large symbol gap, not a usable function name |
| identityservices | bt0 `0x18e16d91c`, bt1 `0x18e148f1c` | same gap (+178492, +28476) | unresolved |
| identityservices | bt5 `0x18db98780` | `__dispatch_client_callout+16` | confirmed (exact to v91) |
| identityservices | bt6 `0x18db3964c` | `__dispatch_once_callout+28` | confirmed (exact to v91) |
| iconservicesagent | PC `0x1c2617198` | `_memcpy+2948`, bounded by `__posix_spawn_file_actions_grow` at `0x1c2618d54` | bounded nearest-lower; likely inside `_memcpy` |
| iconservicesagent | LR `0x1d1ba65f8` | `__pthread_threadid_slow+672`, bounded | bounded nearest-lower |
| iconservicesagent | bt0 `0x18dc5c4b8` | `__st_fmt+5560`, bounded | bounded nearest-lower |
| iconservicesagent | bt1 `0x201256f54` | `__ZN10__cxxabiv130__aligned_malloc_with_fallbackEm` | **exact** |
| iconservicesagent | bt2 `0x201247a4c` | `__ZL28demangling_terminate_handlerv+300` | bounded nearest-lower |
| iconservicesagent | bt3 `0x1af84aafc` | `__ZL15_objc_terminatev+124` | bounded nearest-lower |
| iconservicesagent | bt4 `0x201256424` | `__ZSt11__terminatePFvvE+12` | bounded nearest-lower |
| iconservicesagent | bt6 `0x18db310848` | `__dispatch_client_callout4+36` | bounded nearest-lower |
| iconservicesagent | bt7 `0x18db2c82a0` | `__dispatch_mach_msg_invoke$VARIANT$mp+380` | bounded nearest-lower |
| iconservicesagent | bt8 `0x18db2b6168` | `__dispatch_lane_serial_drain$VARIANT$mp+340` | bounded nearest-lower |
| iconservicesagent | bt9 `0x18db2c8e78` | `__dispatch_mach_invoke$VARIANT$mp+448` | bounded nearest-lower |

Full per-frame records are in `validation/physical-boot-test/20261130-v104-symbolication/crash-symbolication.json`.

## Confirmed vs inferred

Confirmed: iconservicesagent died through a C++ terminate path
(`aligned_malloc_with_fallback` -> `demangling_terminate_handler` ->
`objc_terminate` -> `std::terminate`) from a dispatch mach-event callback;
its PC is inside `_memcpy`. identityservices crashed twice at the same PC
through a `dispatch_once`/`dispatch_client_callout` wrapper, but that PC is in a
symbols gap and cannot be named.

Inferred, not proven: the identityservices fault is an assertion/ABI trap
(sig 5, code `0x600000001`) in an IdentityServices internal routine; the
iconservicesagent terminate was triggered by a bad allocation/path in icon
handling. Neither is proven to be on the LS database/activation path.

No resolved frame intersects LaunchServices database recovery, `lsd`,
SpringBoard startup, `performJournalRecovery`, `restoreInactiveInstalls`, or
`___LAUNCH_SERVICES_*` symbols. The only common infra is dispatch, which is not
diagnostic on its own.

## Conclusion

These crashes are best classified as **auxiliary failures**, not a demonstrated
cause of the presentation stall. The accepted boot's pstore lost all crash
records to ring wrap, so absence there cannot prove these crashes were absent;
equally, their presence here does not prove causation.

## Next step (read-only, no physical action)

Do not chase these crashes further. The unresolved identityservices PC requires
a different symbol source (image/function metadata for subcache `.05`), which
would be a new parser project and is not justified for the lockscreen objective.
The evidence-supported next step remains the v103 finding: explain the
`v=15600` swap/present divergence (`sw=6/pr=4/copied=30326400` accepted vs
`sw=5/pr=4/copied=40435200` reproduction) using the preserved presentation
records, and treat any future boot only as a way to capture pre-wrap IRT/CS and
SpringBoard records if separately authorized.
