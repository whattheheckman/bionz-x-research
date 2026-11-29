# E9109 - Mod Loader v2 `a6100` layout re-checked against a second ILCE-6100 FW 1.00 body

- **Date:** 2026-11-29 (camera session 00:39 local time).
- **Scope:** offline checks of the Mod Loader v2 `a6100` target (`tools/native_camera/mlv2/a6100_layout.py`,
  `core.c`, `mlv2_guard.c`, `mlv2.h`, `mlv2_trampoline.S`; E9103) against the files of the ILCE-6100 body of
  E9106/E9108, plus one owner-approved read-only Senser session that pulled `libtestcmd.so` and `im.elf`.
  **No file was written to the camera; the loader was not built for, installed on or run on this body.**
- **Why:** E9108 showed this body runs a different FW 1.00 build from the E9101 dump the `a6100` target was
  derived from. The loader must match this body before any camera test of a mod.

## 1. Result

| Loader item | `a6100` target (E9101 dump) | This body | Verdict |
| --- | --- | --- | --- |
| `viewUnified2.so` hooks `set_root` / `refresh` / `open_item` | `+0x5acc0c` / `+0x5ad038` / `+0x5ad5fc` | same offsets; each signal unique; replay bytes equal | match |
| PLT stubs `SET_TEXT` / `SET_MODE` (resolved by symbol through `.rel.plt`) | `+0x150030` / `+0x1563c8` | same; `bx pc; nop` veneer present | match |
| V1 anchor (end of `.bss`) | `+0xb7a658` | `.bss` `0xb07d80 + 0x728d8` = `0xb7a658` | match |
| 7th-tab rect slot 6, tables 1 / 2 | `+0x803984` / `+0x803a04` (prefix at `+0x803954` / `+0x8039d4`) | prefix at `+0x803984` / `+0x803a04`, slot 6 at **`+0x8039b4` / `+0x803a34`** (8 zero bytes) | **moved +0x30** |
| `libObj.so` `Event::Event` (`_ZN5EventC1Emhh`) | `+0x840f7d` | dynsym **`0x840fed`** (same instructions; the layout signal ends inside a `blx` whose displacement differs) | **moved** |
| `EventManager::push` | `+0x842529` | dynsym **`0x842599`**; signal unique there | **moved** |
| `g_pEvtMgr` object | `+0x1425c70` | dynsym **`0x1425c60`** | **moved** |
| `g_pEvtMgr` `R_ARM_GLOB_DAT` | GOT `0x1371f44`, `r_info 0x93915` | GOT **`0x1371f34`**, `r_info 0x93915` | **moved** |
| `libObj.so` RW `PT_LOAD` | `p_vaddr 0x12fe5bc`, `p_offset 0x12f65bc`, gap `0x8000` | **`0x12fe5b0`**, **`0x12f65b0`**, gap `0x8000` | **moved** |
| `operator new` PLT entry (`_Znwj`) | ARM entry `+0xfd974` | veneer `0xfd970`, ARM entry `+0xfd974` | match |
| `libtestcmd.so` shim cave `+0x2800`, 2048 B | file ends `0x2760`, `66b30d86...` | file ends `0x2790`, `e763f30b...`; cave past EOF, past RX `filesz 0x203c`, inside the RX last page (ends `0x3000`), no overlap with RW `0xa03c..0xa238` | **cave valid** (file differs) |
| `im.elf` | 21,820 B `ab7eed01...` (hash pin only) | 21,868 B `866729eb...` | differs |

The event-function values of this body equal the layout's recorded **ILCE-6400 2.00** values
(`0x840fed`, `0x842599`), not its A6100 ones.

## 2. Consequence for the existing `a6100` build (static reading, not run)

- **Guard:** `mlv2_guard.c` reads 8 bytes at the `a6100` slot-6 address. On this body those are tab 0's
  rectangle (`11 00 00 00 5b 00 42 00`), not zero. Its fallback then requires the 48-byte prefix before the
  `*_FW200` address, which for `a6100` is the same address, so it stops with result `-14` before any write.
  The existing build therefore refuses on this body instead of corrupting a tab.
- **Core:** `core.c` calls `REF_EV_CTOR` (`libObj + 0x840f7d`) and `REF_EVMGR_PUSH` (`+0x842529`) from
  `post_menu_key()` and reads `REF_EVMGR_DIRECT` (`+0x1425c70`). `core_libobj_ok` only means `libObj.so` is
  mapped; there is no signature check before the calls. On this body those addresses are not the functions.
  This is unreachable while the guard refuses, but it must be fixed before the loader is enabled here.
- Not reviewed: any other `core.c` offset into `libObj.so` or `viewUnified2.so` beyond the items above; the
  menu struct offsets the core uses (`menu + 0x9350`, `+0x1118`, `+0xb60`) are inferred unchanged because
  the surrounding hook code is byte-identical.

## 3. Camera session (read-only)

Command (from the repository root; WinUSB bound for `054C:0D12` and `054C:0336`, libusb 1.0 backend):

```powershell
.\.venv-debugger\Scripts\python.exe -W ignore -m tools.research.a6100_senser_pull --set loader --confirm-service-mode
```

`--set loader` is a second fixed allowlist added to the E9108 collector: `/usr/kmod/usb_extcmd.ko`
(control), `/usr/lib/libtestcmd.so`, `/usr/bin/im.elf`. Same read-only proxy, model check and stop rules.

| Camera path | Bytes | SHA-256 |
| --- | ---: | --- |
| `/usr/kmod/usb_extcmd.ko` | 14,808 | `901cc939ed5407ef93e02799abedb9f717189c34e733d56d935ec33b3483a23d` (third identical read) |
| `/usr/lib/libtestcmd.so` | 10,128 | `e763f30bcc5c832ae6bd148a929434be9a93d0f5f22816d6ff1b9d501c553d3b` |
| `/usr/bin/im.elf` | 21,868 | `866729eb0bc1e6f5aba04d8bf8e45491985afe89a078ccb106a1ce2476865225` |

Neither file equals the ILCE-6100A 1.01 updater copy (`libtestcmd.so` `e7b854e3...`, same size and segment
layout; `im.elf` `de26c4b2...`, 23,240 B). The camera re-enumerated as `054C:0D12` afterwards (status OK).
Receipts (git-ignored): `artifacts/hardware/ilce-6100-1.00-loader-pull-20261129-003932/` and
`artifacts/hardware/a6100-loader-pull-20261129-003932.log`.

## 4. Method and inputs

Checks used this body's `viewUnified2.so` (`6fc9461a...`) and `libObj.so` (`44b48bb1...`) from E9108 and
the two files above. Hooks and rect tables: the layout module's signals and 48-byte `RECT_PREFIX`, searched
over the whole image. Functions, objects, PLT stubs, relocations and segments: `pyelftools` (`.dynsym`,
`.rel.plt`/`.rel.dyn`, program headers); PLT stubs by decoding each ARM PLT entry's GOT target. The SHA-256
gates of `a6100_layout.verify*()` were bypassed on purpose for this comparison; the module itself was not
changed. Scripts were one-off and are not committed; the table above is the result.

## 5. Next boundary

Make the `a6100` loader target correct for this body (rect slots, the five `libObj` items) without losing
the E9101 build, and keep both fail-closed. Options recorded for the owner: runtime selection between the
two known builds with byte checks before every call, or a separate target pinned to this body's hashes.
