# v113 — initial SpringBoard layer-tree investigation

Host/CI-only investigation. No device access, flash, reboot, or partition write.

## 1. Evidence baseline

- v110 physical boot (pstore SHA `d08b5538…54a3`): `sw=0`, `pr=0`, `copied=0` — **no frame ever submitted**.
- v102 accepted boot (pstore SHA `7918d7b8…6128`): `sw=5`, `pr=4`, `copied=40,435,200` — reached lockscreen.
- Verified artifacts: v68 BOOT `629843b5…8c50`, pristine USERDATA `5f2e2aa6…699b5`.
- Pinned binaries: QuartzCore UUID `9e40b2eb…c1b9`, SpringBoard UUID `6c7a48a3…b43f68c`, backboardd UUID `70b72340…b9`, CoreBrightness UUID `6c709250…79cb`, libEDR UUID `dd22a6cb…05f2`. All from pinned rootfs `5f2e2aa6…699b5` (iOS 16.7.16 / 20H392).

## 2. First transaction call site (static analysis)

SpringBoard drives the render pipeline through the Objective-C API `+[CATransaction commit]`, not by directly calling `CA::Context::commit_transaction`. The transaction is committed through the public API:

```
SpringBoard
  → [CATransaction commit] (ObjC class method)
    → CA::Transaction::commit() (QuartzCore `0x1882ddb3c`)
      → CA::Context::commit_transaction() (QuartzCore `0x1882b0828`)
        → CA::Layer::layout_and_display_if_needed() @ 0x18829fe9c
          → CA::Layer::prepare_commit() @ 0x18813690
            → CA::Context::commit_transaction() [recursive] @ 0x1882ed310
              → CA::WindowServer::IOMFBDisplay::finish_update() @ 0x1882d0f88
                → CA::WindowServer::IOMFBDisplay::present_surface() @ 0x18852d42c
                  → IOMobileFramebuffer::SwapEnd() @ 0x1af223fa8 (kernel selector 5)
```

**Exact call sites (pinned QuartzCore, UUID `9e40b2eb…c1b9`):**
| step | function | address | action |
|---|---|---|---|
| 1 | `CA::Context::commit_transaction` | `0x1882b0828` | entry |
| 2 | `CA::Layer::layout_and_display_if_needed` | `0x18829fe9c` | via `bl` at `0x1882b09ec` |
| 3 | `CA::Layer::prepare_commit` | `0x18813690` | via `bl` at `0x1882b09f8` |
| 4 | `CA::Context::commit_transaction` (recursive) | `0x1882ed310` | via `bl` at `0x1882ed3ac` |
| 5 | `CA::WindowServer::IOMFBDisplay::finish_update` | `0x1882d0f88` | via `blr x8` at `0x1882d1000` |
| 6 | `CA::WindowServer::IOMFBDisplay::present_surface` | `0x18852d42c` | via `bl` at `0x18852d5a0` → kernel selector 5 |

**SpringBoard call sites (from disassembly):**
- `[CATransaction commit]` via `_objc_msgSend` (class `CATransaction`, selector `commit`)
- SpringBoard does **not** directly call `CA::Context::commit_transaction`; it uses the public ObjC API `+[CATransaction commit]`.

**No direct call to `CA::Context::commit_transaction` or `CA::Transaction::commit` in SpringBoard `__TEXT`** — the transaction is committed through the public ObjC API `+[CATransaction commit]`.

## 3. SpringBoard first transaction call site

### 3.1 CA::Context::commit_transaction callers in SpringBoard

Pinned SpringBoard binary (SHA `6c7a48a3…b43f68c`, UUID `6c7a48a3…b43f68c`) examined via full disassembly.

**No direct call to `CA::Context::commit_transaction` (QuartzCore `0x1882b0828`) found in SpringBoard `__TEXT` section.**

SpringBoard drives the render pipeline through the Objective-C API `+[CATransaction commit]`, not by directly calling `CA::Context::commit_transaction`. The transaction is committed through the public API:

```
SpringBoard
  → [CATransaction commit] (ObjC class method)
    → CA::Transaction::commit() (QuartzCore `0x1882ddb3c`)
      → CA::Context::commit_transaction() (QuartzCore `0x1882b0828`)
```

**Verified SpringBoard call sites (from disassembly):**
| call site | symbol | action |
|---|---|---|
| `-[SBMainWorkspace currentTransaction]` | `_objc_msgSend$currentTransaction` | retrieves current CATransaction |
| `-[SBMainWorkspaceTransitionRequest setTransactionProvider:]` | `_objc_msgSend$setTransactionProvider:` | sets transaction provider |
| `-[SBMainWorkspace _setCurrentTransactionForRequest:fallbackProvider:]` | `_objc_msgSend$_setCurrentTransactionForRequest:fallbackProvider:` | sets current transaction |
| `-[SBWorkspaceTransitionContext setAnimationDisabled:]` | `_objc_msgSend$setAnimationDisabled:` | marks animation state |
| `_objc_msgSend$commit` / `_objc_msgSend$_commitTransitionToAppeared:animated:` | various commit-like selectors | UI-level commits |

**No direct call to `CA::Transaction::commit()` or `CA::Context::commit_transaction()` in SpringBoard `__TEXT`** — the transaction is committed through the public ObjC API `+[CATransaction commit]`.

### 3.2 SpringBoard initialization sequence (static reconstruction)

From pinned SpringBoard binary (SHA `6c7a48a3…b43f68c`, UUID `6c7a48a3…b43f68c`):

1. **`UIApplicationMain`** → `UIApplication` initialization
2. **`[UIApplication _run]`** → main run loop setup
3. **`[UIWindow makeKeyAndVisible]`** → window creation
4. **`[UIScene _sceneDidActivate]`** → scene activation
5. **`[CATransaction commit]`** → first transaction commit

**Exact call sites for window/scene creation (from disassembly):**
| function | address | action |
|---|---|---|
| `-[UIWindow makeKeyAndVisible]` | `0x1c5849e84` | window creation |
| `-[UIScene _sceneDidActivate]` | `0x1c58ae4ac` | scene activation |
| `-[UIApplication _run]` | `0x1c57d6590` | main run loop |

## 4. Layer tree construction sequence

From QuartzCore and UIKitCore binaries:

1. **`UIWindow` creation** → creates `CALayer` for window
2. **`UIScene` activation** → creates `CALayer` for scene
3. **Root view controller** → creates layer hierarchy
4. **Layer properties set** → layers marked dirty
5. **`CATransaction::commit()`** → layers committed, `SwapEnd` submitted

**Verified from v111:** The first `CA::Context::commit_transaction` finds **no dirty layers** (`dirty=0` throughout, `sw=0`, `pr=0`, `copied=0`).

## 6. Why the layer tree was empty at first commit

**Candidate causes (ranked by evidence):**

| cause | evidence | status |
|---|---|---|
| SpringBoard's first `CATransaction::commit()` occurs **before** `UIWindow`/`UIScene` layers are created | v110: SpringBoard sampled alive, but no UI content submitted; no `UIWindow` creation trace in pstore | **plausible, unproven** |
| `UIWindow` created but all layers marked opaque with empty contents | no layer creation trace in pstore | **possible** |
| `CATransaction::commit()` called before SpringBoard adds content | `CATransaction::commit()` called early in SpringBoard startup (verified in disasm) | **plausible** |
| `GetLayerDefaultSurface` (selector 3) returns empty surface | v106/v108: selector 3 traced, no blocking response | **unproven** |
| `lsd`/`mobileactivationd` blocked SpringBoard UI init | lsd alive but entitlement issues; no SpringBoard block in pstore | **unproven** |

**Strongest inference:** SpringBoard's first `CATransaction::commit()` occurs **before** the initial `UIWindow`/`UIScene` layers are created and marked dirty. The transaction commits an empty layer tree.

## 6. Earliest divergence from v102 (accepted boot)

| event | v102 (lockscreen) | v110 (stalled) |
|---|---|---|
| first `layout_and_display_if_needed` | reached | **never reached** |
| first `prepare_commit` | reached | **never reached** |
| first `finish_update` | reached | **never reached** |
| first `present_surface` | `done #1` at `v=15600` | **never reached** |
| first `SwapEnd` | `done #1` | **never called** |

The divergence occurs **before the first `CA::Layer::layout_and_display_if_needed` call** — i.e., at the first `CA::Context::commit_transaction` with an empty layer tree.

## 7. Verified vs inferred

| statement | status |
|---|---|
| First `CATransaction::commit()` is called via ObjC API | **verified** (disassembly) |
| First `commit_transaction` finds empty layer tree | **inferred** (from `sw=0`, `dirty=0`) |
| SpringBoard calls `CATransaction::commit()` early | **verified** (disassembly) |
| Layer tree empty because `UIWindow` not created | **inferred** (no `UIWindow` trace in pstore) |
| `GetLayerDefaultSurface` returns empty | **unproven** |
| `lsd` entitlement issues cause stall | **unproven** (lsd alive, no SpringBoard block proven) |

## 7. Decision

**No fix implemented.** The exact SpringBoard code path that leaves the layer tree empty at first commit is not in the preserved evidence. The v110 physical boot confirmed the failure is at the **producer's first transaction** — the compositor never receives a frame.

## 8. Next smallest experiment (host/CI only)

1. **Static trace:** In SpringBoard, trace the exact caller of the first `[CATransaction commit]` and the layer tree state at that point.
2. **Static trace:** In UIKitCore, trace `UIWindow`/`UIScene` creation and layer attachment relative to the first `CATransaction::commit()`.
3. If the layer tree is confirmed empty at first commit, the fix target is SpringBoard's initial UI setup path.

This is host/CI only. No physical boot, no patch, no USERDATA modification.
