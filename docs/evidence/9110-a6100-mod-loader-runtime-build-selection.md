# E9110 - Mod Loader v2 `a6100` target selects between the two known ILCE-6100 FW 1.00 builds at run time

- **Date:** 2026-11-29.
- **Scope:** source change to the Mod Loader v2 `a6100` target (`tools/native_camera/mlv2/mlv2_guard.c`,
  `core.c`, `a6100_layout.py`), new offline tests, and builds. **Offline only: no camera access, no USB, no
  QEMU run. The loader was not installed on or run on any camera.**
- **Why:** E9109 found that the user's ILCE-6100 body runs a second FW 1.00 build, the E9101 dump build being the first. On that second build,
  the `a6100` target's 7th-tab rect slots and five `libObj.so` event items are at other offsets. The owner
  chose run-time selection in the existing target (one `a6100` build for both bodies) over a second target.

## 1. Design

Both known builds share the view hooks, PLT stubs, V1 anchor and shim cave (E9109 section 1). Only two
things differ, and each is now chosen at run time from the bytes in the live process:

| Item | E9101 dump build | E9109 build | How the target chooses |
| --- | --- | --- | --- |
| 7th-tab rect slot 6, tables 1 / 2 (`viewUnified2.so`) | `+0x803984` / `+0x803a04` | `+0x8039b4` / `+0x803a34` | **Guard.** Slot bytes = stock (8 zero) or patched -> primary pair. Otherwise the 48-byte tab prefix must sit right before the alternate pair, and the alternate slots must hold stock bytes. Only then is the alternate pair used. Anything else stops with `-14` before any write. |
| `Event::Event` | `+0x840f7d` | `+0x840fed` | **Core.** `a6100_libobj_refs()` compares 13 bytes from the Thumb entry with the common signature `b50446416000af027243721420`. |
| `EventManager::push` | `+0x842529` | `+0x842599` | Core: 12 bytes, `e9f04184b0044602af08460d`. |
| `operator new` PLT entry | `+0xfd974` | `+0xfd974` | Core: three ARM words checked against the masks `add ip,pc,#` / `add ip,ip,#` / `ldr pc,[ip,#]!`. |
| `g_pEvtMgr` | `+0x1425c70` | `+0x1425c60` | Taken from the build whose three code checks passed. Read only after a match. |

- **Guard (`mlv2_guard.c`).** The guard already had an alternate-table fallback, written for the a6400 FW 2.00
  layout, with macros named `RECT_TBL*_SLOT6_FW200`. On `a6100` both names pointed at the primary pair, so
  the fallback could never succeed. They now point at the E9109 pair. The mechanism is unchanged; a comment
  at the definitions explains the reuse of the `_FW200` names. The mapped-range check
  (`maps_ok()`: `RECT_TBL1_SLOT6` .. `RECT_TBL2_SLOT6_FW200 + 8`) covers both pairs.
- **Core (`core.c`).** `post_menu_key()` on `a6100` now looks up a table of two candidate sets and calls
  nothing unless one set's three code checks all pass. If neither passes, it logs `libobj_refused` with the
  bias and returns 0. The checks run in the order listed: the E9101 set first, then the E9109 set. The two
  sets' code addresses differ by 0x70, so on either real build the other set's checks read the middle of a
  function and fail. The tests below cover this for the real E9109 file; on the E9101 file it is inferred.
- **Other targets.** The ILCE-6400 and ILCE-6400A paths of `post_menu_key()` were rewritten to use local
  variables. Their `core.bin` and `mlv2_guard_arm` are byte-identical to HEAD `9e169ed` (section 3).
- **`a6100_layout.py`.** The E9101 tables and verifiers are unchanged. Added: `E9109_BUILD` (hashes of this
  body's `viewUnified2.so`, `libObj.so`, `libtestcmd.so`, `im.elf`; rect tables; `libObj` events; GOT
  relocation; RW segment), `identify()`, `verify_e9109()`, `verify_libobj_e9109()` and `verify_cave_e9109()`. Each
  new verifier is pinned to that build's SHA-256. The E9101 verifiers still refuse the E9109 files.

## 2. Tests

| Test | What it runs | Result |
| --- | --- | --- |
| `tools/native_camera/mlv2/test_mlv2_guard_host_a6100.py` (new, WSL) | The `a6100` guard and a stand-in process, both built for the host with `-DMLV2_HOST_TEST -DMLV2_TARGET_A6100`. Freeze, PC check, `POKETEXT`, readback and rect fallback run for real over `ptrace`. The stand-in (`host_test_target.c`, new `a6100_*` modes) lays out each build's tables. | 5/5 PASS: E9101 layout `check` writes nothing; E9101 `install` patches the primary slots and leaves the alternate addresses alone; E9109 `install` patches the alternate slots and leaves tab 0's rect (at the primary address) unchanged; a layout with neither prefix is refused with `MLV2_RESULT=-14` and nothing changes; a second E9109 install is `ALREADY_INSTALLED` with nothing changed. |
| `tools/native_camera/mlv2/test_mlv2_guard_host.py` (existing, default target) | Regression. | ALL GUARD CASES PASSED |
| `tests/test_mlv2_a6100_libobj_select.py` (new, Unicorn) | Runs `post_menu_key()` from the built `a6100` `core.elf` (Thumb). The three `libObj` functions are stubs that record their call address and arguments, and every syscall fails. | 5/5 OK. Constructed E9101 image: calls `+0xfd974`, `+0x840f7c`, `+0x842528` with `(16)`, `(ev, 0x15010102, 4, 1)`, `(mgr, ev, 1)`, returns 1. Constructed E9109 image: the same calls at `+0xfd974`, `+0x840fec`, `+0x842598`. No signature: no call, returns 0, refusal logged. E9101 image with one byte of `push` changed: no call. **Real E9109 `libObj.so`** (`44b48bb1...`, `g_pEvtMgr` seeded because it is `.bss`): E9109 addresses selected. |
| `tests/test_mlv2_a6100_layout_e9109.py` (new) | `a6100_layout` against this body's pulled files (E9108/E9109, git-ignored; skips if absent). Also checks that the C sources carry the same E9109 values. | 6/6 OK |
| `tests/test_mlv2_a6100_layout.py` (existing) | Needs the E9101 dump's files, which are not in this checkout. | skipped (not run) |
| `tests/test_mod_loader.py`, `tests/test_mlv2_sd_boot.py` | Regression. | OK, with existing skips (missing ELFs; `REA-Ubuntu-24.04` gcc) |

## 3. Builds

Toolchain: the root-free GCC 15 `arm-linux-gnueabi` in `artifacts/toolchain/` (E9107). The uncommitted
`-std=gnu11` change to `build_wsl.sh` was in place for every build, including the HEAD builds.

```bash
# inside WSL, repository root, toolchain bin on PATH
bash tools/native_camera/mlv2/build_wsl.sh artifacts/tests/mlv2-a6100-runtime-select-20261129T085337Z --target a6100
bash tools/native_camera/mlv2/build_wsl.sh artifacts/tests/mlv2-ilce6400-default-20261129T085337Z
bash tools/native_camera/mlv2/build_wsl.sh artifacts/tests/mlv2-ilce6400a-20261129T085337Z --target ilce_6400a
python3 tools/native_camera/mlv2/test_mlv2_guard_host_a6100.py artifacts/tests/mlv2-a6100-runtime-select-20261129T085337Z artifacts/tests/guard-host-a6100-20261129T085337Z
```

| Target | `core.bin` SHA-256 | `mlv2_guard_arm` SHA-256 | vs. HEAD `9e169ed` (same toolchain) |
| --- | --- | --- | --- |
| `a6100` | `ceb048efe0c0ca8466b3fd731569eb18013e6bd6600d0f93935f3faac7865b83` (10,784 B) | `e5d1c73226d9d36f8c98bd6404c347290ca96fa9b6b98f74957feb9c58023f6d` | changed (HEAD core `2678042e...`, guard `ead35176...`) |
| default (ILCE-6400) | `be1a038ce9db0710493121118aa56b6cc8fa3dc21105223dd03c9fb82723bd67` | `ff42c9a8462c403d0cd32f1dc38cec217e49e579b478493ce1ee3596fe09dc36` | identical |
| `ilce_6400a` | `0f2a2d8e6256f0292290772d28955ffa2cd747b6be2ea4394a59d8b1079e1bc5` | `a3b3c858402b3d3501970e1be04f7d4005ac01c9397ab546996eb63da7c0b3f6` | identical |

`a6100` `mlv2.req` is `58945f41...` (1,124 B). The HEAD builds came from a temporary `git worktree` that has
since been removed.

## 4. Assumptions and limits

- The rect-prefix fallback needs the 48-byte tab prefix to appear just before the alternate slots. A third
  build with yet another layout is refused (`-14`), not handled.
- The core checks match bytes at fixed candidate addresses. A third `libObj.so` build with the functions at
  other offsets calls nothing and logs `libobj_refused`; MENU-key posting is then off, and nothing else
  changes.
- The E9101 build's acceptance by the new core is shown only with a constructed image built from the
  signatures. The E9101 `libObj.so` is not in this checkout. E9109 records the E9101 functions as the
  same instructions, and the signatures came from the layout module's E9101 signals.
- `g_pEvtMgr` is `.bss`. Its run-time value was seeded in the tests, not observed.
- Not reviewed, as in E9109: any other `core.c` offset into `libObj.so` or `viewUnified2.so`, and the menu
  struct offsets.
- Not run: QEMU `sony-a6100` (needs a dump of this body), any camera install, or a physical MENU-key post.

## 5. Next boundary

A loader install on the user's body needs a separate, explicit go-ahead. It also needs a write path, which
E9106/E9109 do not provide (the debugger is not installed; Senser pushes to `/usr` fail with error 130).
A possible step before that is the `a6100` guard's `check` mode on the body. It writes nothing, but it
briefly freezes `im.elf` over `ptrace`, so it also needs its own go-ahead. On the host it reports only the hook and shim
state (`STATE hooks=stock ... shim=zero`), not which rect pair it would use.
