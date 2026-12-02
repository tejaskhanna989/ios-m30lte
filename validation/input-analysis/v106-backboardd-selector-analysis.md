# v106 — backboardd selector analysis against the pinned IOMobileFramebuffer contract

CI/host only. No device access, boot, patch, rebuild or partition write.

## 1. Provenance and verification

CI run `46474889131` (`ios-abi-extract.yml`) re-extracted the pinned root
`5f2e2aa6a80aea489946287d8cc32ef0ff6a1905a0d2923e8d4324163bb699b5`
(ipsw `v3.1.751`). Pinned binary hashes and UUIDs are preserved in
`validation/physical-boot-test/20261130-v106-selector-contract/`
(`selector-evidence.json` SHA `41d7cebb…2d29e`, `SHA256SUMS`).

| binary | SHA-256 | LC_UUID |
|---|---|---|
| IOMobileFramebuffer | `8064962763d0c55966b2ffcc03a0baef41dd80051f2a040ab7757aae11c9ba45` | `afd11f8e008f3276bd72c0e0d96cffa6` |
| backboardd | `7aa6f8bf5ea2c3634fb8c8916a4e9c3c84508de78eccf57ca65c1ae4f676267c` | `70b72340737a39738b474e9970f4ecb9` |
| IOKit | `cfd0a2780cd81f368f71904da038f36b7a4c2575213e01a4789df7b2752e3ae9` | `bcae5dd845f9387792cb44190c3bad70` |
| CoreBrightness | `ed93a194bacff00ae0308f34c130427dd3b4a2bd57607cb45689d64808f2fea2` | `6c7092504a87363088ef325ae48779cb` |
| libEDR | `204ecbcf5615c400a91f56275a884e0824eddaa2a065f75e8872b5b6f220b963` | `dd22a6cb692d3f8b9fc0a6b7fe8c05f2` |
| QuartzCore | `b136667d82490fcd9868ec96941b3397d61b03bbe58efce23ac8ec0df6ce7d0c` | `9e40b2eb260c3af1ae45a1a551a8c1b9` |
| BackBoardServices | `2b67ea2f88b40f9fc743cdb5947cc2f242a38dbebc0a6538493922e69e99e3de` | `a9d6b8ce7863381fb1ab1055a11412d5` |
| SpringBoard | `6c7a48a357188fc1820cca0ef70cc1c9c65085878309dd87d1bbb3254b43f68c` | `22034aba9a9a3b9493a5a0de02befd2e` |

All eight carry LC_BUILD_VERSION platform iOS(2), min OS 16.7.0, SDK 16.7.3 —
consistent with the pinned 16.7.16 / 20H392 release. Companion and main DSC UUID
`51ccba451fc23f19aed047050bdf009a` was verified in v104. Reproduction pstore raw
SHA `076d7f12…950ca`; decoded SHA `21c42384…95dfb3`.

## 2. Selector contract (from the pinned disassembly, not guessed)

Kernel `externalMethod` (v68 source) handles only selectors 3,4,5,6,7,8,12,18,28,72.
Every other selector falls through `default:` with `ret = kIOReturnSuccess`,
`outCount = 0`, scalar outputs zeroed, and `bzero(structureOutput, structureOutputSize)`.
Therefore all six selectors below are **accepted but not implemented**: shape is
returned as success, content is zero-filled, and no client-visible error is raised.

| sel | genuine client expectation (pinned IOMFB) | captured reproduction call | kernel response | assessment |
|---|---|---|---|---|
| 79 GetBlock | `_kern_GetBlock` 0x1af224cac: scalar[0]=block ID, scalar[1]=byte offset; struct output is the destination chunk; loop advances offset by 0x1000 until requested size, propagates IOKit return | `in=2/0 s0=0x40 s1=0x0 out=0/40` | success, 40 zero bytes | shape valid; **content zero/unknown**. Block ID 0x40 and 40-byte meaning remain unresolved. One chunk only (40<0x1000), so no client loop/wait. |
| 74 SupportedFrameInfo | `_kern_SupportedFrameInfo` 0x1af227c60: one scalar info type, one scalar output (count), 64-byte struct output | **no record** in this capture | would be success, scalarCount=0, 64 zero bytes if called | v67 had `sel 74 in 1/0 out 1/64`. This capture's ring starts after early startup, so absence is not evidence of no call. **Unresolved**; a zero count could make backboardd see no supported modes. |
| 84 SetContrast | `_kern_SetContrast` 0x1af228854: 4-byte struct input, no outputs | `in=0/4 s0=0 out=0/0` | success, no state change | shape valid; value zero. No observed blocking semantics. |
| 50 SetBrightnessCorrection | `_kern_SetBrightnessCorrection` 0x1af224b78: two scalar inputs, no outputs | twice `in=2/0 s0=0x10000 s1=0 out=0/0` | success, no state change | shape valid; plausibly brightness correction 65536. No blocking semantics. |
| 68 SetParameter | `_kern_SetParameter` 0x1af223e54: scalar ID<=0x13; ID 8 handled locally; others selector 0x44 with one scalar ID + struct input `count*8` | twice `in=1/8 s0=0x7` and `s0=0x6` | success, no state change | shape valid (IDs 7 and 6, one 64-bit value). No blocking semantics. |
| 55 SetMatrix | `_IOMobileFramebufferSetMatrix` 0x1af2237d0: one scalar kind + 72-byte struct input, no outputs | `in=1/72 s0=0x9 out=0/0` | success, no state change | shape valid; no blocking semantics. GetMatrix (sel 54) not captured. |

## 3. Could any response stop backboardd?

All six genuine wrappers propagate `IOConnectCall*`'s synchronous return; none is
a wait primitive. Selector 79's loop is bounded by the caller's requested size
(40 bytes here -> one call); it cannot spin indefinitely on success. The kernel
returned `kIOReturnSuccess` for every call, so there is no error-driven retry or
abort visible. **No captured selector response can, by itself, make backboardd
wait indefinitely.** Zero-filled content could still make a client take a wrong
branch (e.g. empty SupportedFrameInfo count, unknown block bytes), but that is an
**inference**, not proven by these logs. The current evidence does not establish
that any of these selectors caused composition to stop.

## 4. Sequence consistency and exact last operation

Reproduction order: sel79(40), sel84, sel50, sel68(7), sel68(6), surface create id2,
sel4 SwapBegin, staged #1, sel5 SwapEnd, sel3, sel55, sel50, staged #2,
present #1, ... present #4. This matches the v67 normal startup order
`79(40) -> 84 -> 50 -> 68 -> 4 -> 68 -> 5 -> 3 -> 55` (v67 also had earlier
`79(1580)`, `74`, `12`, `6`, `27`, `17` outside this ring window). Hence the
selector sequence is **consistent with normal startup up to the first presents**;
the interruption occurs after presentation begins, not at selector initialization.

Exact last successful operations:
- `wait #8 token=4 before=3 done=3` (non-blocking SwapWait; v67/0444 semantics).
- `present #4 copied=10108800 skip=12 mask=0x1`, then `done #4`, then
  `notify mask=0x0 done=4` — notification emitted to **no registered callbacks**.
- A fifth SwapEnd is implied by `sw=5` at `v=6000` but its staging line is
  suppressed by the `fSwapCalls <= 4` diagnostic cap; it was folded into present #4.
- From `v=6000` onward only heartbeats `sw=5 pr=4 copied=40435200 dirty=0` occur.

## 5. Strongest supported explanation

The captured selector traffic was normal in shape and returned success with
zero-filled content. There is no evidence of an indefinite wait, an error retry,
or an interrupted selector path. Combined with v105 (`dirty=0`, vsync timer alive,
`done/notify` emitted), the strongest supported explanation remains: **the
producer (backboardd/CoreAnimation) stopped issuing new SwapEnd work after the
fifth swap, for a reason upstream of the framebuffer and not captured here.**
The zero-filled selector responses are a plausible but unproven upstream
influence; their semantic correctness (especially block 0x40 and sel74 count) is
unresolved and cannot be blamed without new evidence.

## 6. Smallest next experiment (no device)

Use the already-extracted pinned `backboardd` and IOMFB disassembly host-side to
trace what block ID `0x40` (40-byte chunk) and SupportedFrameInfo count 0 change
in backboardd's startup path. If a concrete branch is found, compare it with the
captured IOKit call ordering; do not synthesize a response. No physical boot or
kernel patch is justified by this report.

## 7. Unresolved

- Byte layout/meaning of GetBlock ID `0x40` and whether 40 zero bytes are valid.
- Whether selector 74 was called earlier and what count 0 would do.
- Effect of SetParameter IDs 7/6 and SetMatrix kind 9 on composition scheduling.
- Why backboardd stopped issuing SwapEnd after the fifth swap.
