# E9111 - ILCE-6100 native USB debugger: registration, install procedure and rollback

- **Date:** 2026-11-29. Sections 1-7 were written **before** any camera session (procedure record);
  section 8 is appended after the run and is empty until then.
- **Scope:** register the ILCE-6100 (FW 1.00) as a Senser FileControl debugger target, make the
  installer usable on this Windows host, and define the install and rollback procedures. The host and
  offline work in sections 1-6 is complete and involved **no camera session**: the only camera contact
  was standard USB descriptor reads during host verification. Installing the debugger (section 7)
  **writes to the camera** and is gated on the owner's explicit go-ahead.
- **Authorization:** the owner asked for the debugger to be installed so the body can be driven in the
  repo's QEMU `sony-a6100` machine. The write set in section 7 is the part still awaiting the owner's
  confirmation; nothing in sections 1-6 wrote to the camera.
- **Related:** E9106 (read-only onboarding and compatibility; named this install as its next
  boundary), E9108 (WinUSB + libusb 1.0 is required for large Senser reads), E9102 (`/usr` is not
  writable on this body; error 130), E9104 (`/setting/mlv2_sd_boot.sh`, so `/setting` has been written
  before), E0668 (service-mode driver staging), E0414/E0643 (partition-read practice),
  `docs/NATIVE_USB_DEBUGGER.md`.

## 1. Why this is on the critical path for QEMU

`tools/research/qemu_boot_inputs_a6100.prepare` needs **raw partition images** plus a
`partitions.txt` map. E9106 established that Senser FileControl cannot supply either:

| Attempted source | Result |
| --- | --- |
| `/proc/partitions`, `/proc/mounts`, `/proc/cmdline`, `/proc/version`, `/proc/cpuinfo`, `/proc/iomem` via Senser | All reads returned **0 bytes, no error** (procfs reports size 0 to a size-based read) |
| `/lib/libc.so.6`, `/lib/libc.so` via Senser | Senser file control error 130 (absent at those paths) |

Re-confirmed offline on 2026-11-29 against the stored bundle
(`artifacts/onboarding/ILCE-6100-FW1.00-20261128-192524.zip`): the six `proc/*.txt` entries have
`Length = 0` inside the zip itself, so this is the camera's reply, not a local extraction artifact.

Senser therefore yields no partition map and no block-device reads, while the native debugger gives a
camera-side `open(O_RDONLY)` + `pread` path (`camera_debugger read`) and a real `exec`, which is what
Stage C4 of the port plan needs. **This is inference about capability, not a demonstration:** no
debugger has ever run on an ILCE-6100.

## 2. Target registration (C2 decision: compatible)

The repository's own evaluator, run offline on the stored bundle:

```powershell
.\.venv-debugger\Scripts\python.exe -m tools.research.onboard_debugger_bundle `
    artifacts\onboarding\ILCE-6100-FW1.00-20261128-192524.zip
```

| Item | Observation |
| --- | --- |
| Identity | `ILCE-6100`, model code `0032851510`, FW `1.00` |
| `usb_extcmd.ko` | 14,808 B, SHA-256 `901cc939ed5407ef93e02799abedb9f717189c34e733d56d935ec33b3483a23d`; normalized `9d7c97bdb8015cde3882d39379a18ebb2b0678ba5b517e50e620a5f54019d0d8` = verified ILCE-6400 2.00 baseline |
| `libusbcmd.so` | 15,996 B, SHA-256 `9f2dd49dfae785aad9fbc1abf53c6d4179b8540c3e68ee1ca06eb2497bb71644`, byte-identical to the verified 6400 2.00 **updater** variant |
| Verdict | `usb_extcmd.ko baseline match: True`, `libusbcmd.so baseline match: True` |

The same two digests were produced by an independent earlier read of the same body stored in
`artifacts/hardware/ilce-6100-1.00-pull/` (host `Get-FileHash`, 2026-11-29): **two reads agree.**

Registered as `ilce_6100` in `src/a6400/targets/usb_debugger_compat.py` with
`qualification="qualified_offline"`, `bootstrap_mode="senser_ff01"`, and only the 15,996 B
`libusbcmd.so` variant accepted (the 15,948 B camera build was never seen on this body).

**The label is deliberately not `"verified"`:** matching digests prove the USB command **ABI**, not
that the payloads execute on this body.

### Deploy gate added (E9106 asked for it)

E9106 noted that no deploy path checked a spec's qualification level, so merely registering the body
would have enabled an automatic install. `require_install_opt_in` in
`tools/deploy_native_usb_debugger.py` now refuses to install on any target whose `qualification` is
not `"verified"` unless `--allow-unverified-target` is passed; `tools/setup_usb_debugger.py` prints
`[REFUSED] No files were modified on your camera.` and exits 2. Both the verified targets' existing
behaviour and this refusal are covered by tests.

## 3. Payload identity and runtime requirements (offline)

Fetched by `ensure_payload_binaries` from the pinned GitHub release
(`ivica00/sony-a6400-research`, tag `usb-debugger-binaries-v1`) and SHA-256 verified against the
digests pinned in `PAYLOAD_ASSETS`:

| Payload | Size | SHA-256 |
| --- | --- | --- |
| `devcrashday_a6400/a6400_usb_debugd.elf` | 11,384 B | `c5bb9c143a0e354c6474c186f61afb1fca2fd775742372a38a0f1301e1838f5f` |
| `devcrashday_a6400/hook/usb_debug_launcher.so` | 6,284 B | `a6f368cc3ce4efc00c1b4f094271a0b99aebba9a7940492c60dd7c50033fa5e4` |

Both are well under the installer's 32,768 B small-transfer bound. Offline ELF inspection:

| Property | Daemon | Launcher |
| --- | --- | --- |
| Class / endian / machine | 32-bit LE `EM_ARM` | 32-bit LE `EM_ARM` |
| `e_flags` | `0x05000200` (EABI 5, soft-float) | `0x05000200` (EABI 5, soft-float) |
| `PT_INTERP` | `/lib/ld-linux.so.3` | (shared object) |
| `DT_NEEDED` | `libc.so.6` only | `libc.so.6` only |
| Imported symbols | 34, all plain glibc/POSIX | 13, all plain glibc/POSIX |

The daemon imports only `__errno_location`, `_exit`, `close`, `closedir`, `dprintf`, `dup2`,
`execve`, `fcntl`, `fork`, `geteuid`, `getgid`, `getpid`, `getuid`, `ioctl`, `kill`, `memchr`,
`memcpy`, `memset`, `open`, `opendir`, `pipe`, `poll`, `pread`, `ptrace`, `read`, `readdir`,
`setpgid`, `signal`, `snprintf`, `strchr`, `strtoul`, `syscall`, `usleep`, `waitpid`; the launcher
only `__errno_location`, `_exit`, `access`, `close`, `dup2`, `execve`, `fork`, `getuid`, `open`,
`setsid`, `unlink`, `waitpid`, `write`. No versioned, Sony-specific or `__isoc23_*` symbol appears.

**Assumption (not observed):** the A6100's `libc.so.6` exports this set. The A6100 libc was never
obtained (E9106, error 130), so this rests on the body's `libusbcmd.so` being byte-identical to the
6400's and linking the same `libc.so.6`/`ld-linux.so.3` generation.

## 4. Host USB route (no Zadig change needed; supersedes the plan's C0)

Read-only host verification, 2026-11-29. Registry `Service` for both relevant IDs:

| USB ID | Driver service | Package |
| --- | --- | --- |
| `054C:0D12` (Mass Storage) | `WinUSB` | `oem155.inf`, `ILCE-6100` |
| `054C:0336` (Senser service mode) | `WinUSB` | `oem156.inf`, `ILCE-6100 Senser (service mode)` |

The body is on WinUSB, not the libusb-win32 binding the port plan's Stage C0 assumed. Per **E9108**
that is the better state: large Senser reads **fail** on libusb-win32 and **succeed** on WinUSB with
libusb 1.0. The plan's C0 Zadig step is therefore obsolete and **was not performed**.

What was wrong on this host is only pyusb's backend choice. Observed with descriptor reads only:

| Backend | Result |
| --- | --- |
| pyusb default (`ctypes.util.find_library('libusb-1.0')` -> `None`, so `libusb0` -> `C:\Windows\System32\libusb0.dll`) | **0** `054C` devices visible |
| `libusb1` primed with `libusb_package`'s bundled `libusb-1.0.dll` | `054C:0D12` = `Sony` / `ILCE-6100`, interface class `0x08`, subclass `0x06`, protocol `0x50`, endpoints `0x81`/`0x02` (bulk, 512 B) |

`tools/usb_backend.py` now holds this one-call fix (`register_libusb1_backend`), and
`tools/setup_usb_debugger.py`, `tools/deploy_native_usb_debugger.py` and
`tools/rollback_native_usb_debugger.py` all call it before PMCA enumerates.
`tools/research/a6100_senser_pull.py` delegates to the shared helper so every live tool selects the
same backend. Without it the installer would have reported "no camera found" on this host.

## 5. Inputs and tool identities

| Item | Identity |
| --- | --- |
| Host | Windows 10 Pro 10.0.19045; Python 3.15.1 in the git-ignored `.venv-debugger` |
| Repository | branch `a6100-onboarding-e9106`, on top of `1cffc53` (E9110) plus this change |
| Camera | ILCE-6100, FW 1.00, model code `0032851510`, serial-bearing WinUSB binding, direct USB port |
| PMCA | `.cache/Sony-PMCA-RE` (fetched by `ensure_pmca_on_path`; exact commit **not recorded** - same gap as E9106) |
| USB backend | pyusb `libusb1` primed with `libusb_package`'s `libusb-1.0.dll` |
| Payloads | the two SHA-256-pinned files in section 3 |
| Test suite | `python -m unittest discover -s tests -q`: **2819 tests, OK, 344 skipped**, 0 failures (before the gate was added); re-run after the gate, see section 8 |

## 6. What the install writes (exact write set)

`upload_and_verify_debugger` makes exactly three camera-side changes, each read back:

| Order | Path | Change | Verification |
| --- | --- | --- | --- |
| 1 | `/setting/a6400_usb_debugd.elf` | create, 11,384 B | `readFile` must equal the uploaded bytes, else stop with preload untouched |
| 2 | `/setting/usb_debug_launcher.so` | create, 6,284 B | same |
| 3 | `/etc/ld.so.preload` | **create** with `/setting/usb_debug_launcher.so\n` | `readFile` must equal the desired bytes |

`/etc/ld.so.preload` did **not** exist before (E9106: `preload_existed: false`), so step 3 creates it
rather than appending. The installer saves `ld.so.preload.before` (empty) and `ld.so.preload.after`
plus a `manifest.json` into a new `artifacts/hardware/native-usb-debug-deploy-ilce_6100-<stamp>/`.

The result is a persistent **root USB server with arbitrary shell, file and process-memory access**
(`docs/NATIVE_USB_DEBUGGER.md`). `/setting/disable_usb_debug` suppresses future launches but does not
stop a running process.

### Rollback (written before the run, as required)

`tools/rollback_native_usb_debugger.py`, through Senser FileControl DELETE/WRITE
(`SonySenserCamera.deleteFile` exists; the `SenserPlatformBackend` wrapper does not expose it):

```powershell
.\.venv-debugger\Scripts\python.exe -m tools.rollback_native_usb_debugger `
    --receipt artifacts\hardware\native-usb-debug-deploy-ilce_6100-<stamp> --confirm-service-mode
```

1. `/etc/ld.so.preload` **first**, so the hook stops loading before its library disappears. The
   pre-install state is read from the deploy receipt, never guessed: with
   `preload_existed_before: false` (the A6100 case) the file is **deleted**; otherwise the recorded
   bytes are written back with only this launcher's line removed. A receipt that does not record
   `preload_existed_before` is refused.
2. `/setting/usb_debug_launcher.so` deleted.
3. `/setting/a6400_usb_debugd.elf` deleted.

Each step is verified by a follow-up read: "removed" requires Senser error 130 afterwards, and a
silently ignored delete is reported as `verification_failed`, stopping the run rather than claiming
success. Paths already absent are reported `already_absent`, so the tool is safe to re-run after a
partial install. Offline tests cover the A6100 delete case, the restore case, step ordering,
idempotency, partial installs, and both verification failures.

## 7. Install procedure (awaiting the owner's go-ahead; not yet run)

Pre-flight: camera in Mass Storage mode on the same direct USB port, charged battery, SD card left
exactly as it is, no other Sony/PMCA software running, payloads already fetched and verified.

```powershell
.\.venv-debugger\Scripts\python.exe -W ignore tools\setup_usb_debugger.py --allow-unverified-target
```

Expected: `[0/4]` USB backend line; `[1/4]` `ILCE-6100 (code=0032851510, FW=1.00)`; `[2/4]` payloads
already present (no download); `[3/4]` Senser entry, compatibility PASS, three writes read back;
`[4/4]` receipt directory path; then an interactive prompt to power-cycle before
`tools/camera_debugger.py info` and `exec uname -a`.

Expected receipts: the deploy directory with `manifest.json`
(`state: deployed_and_verified`, `preload_verified: true`, `preload_existed_before: false`,
per-file `readback_verified: true`), `ld.so.preload.before` (0 B), `ld.so.preload.after`
(`/setting/usb_debug_launcher.so\n`), `kmod__usb_extcmd.ko`, `lib__libusbcmd.so`; plus the console log.

Failure handling: no retry of an uncertain transfer. If a read-back mismatches, the installer stops
before the next step. If the Senser session dies mid-install, run the rollback and verify all three
paths before using the camera. Afterwards: camera responsive, `/proc/uptime` monotonic, `/tmp_bt`
clean, normal `054C:0D12` enumeration.

Not authorized by this record: any partition read (Stage C4), `/dev/mem`, bulk memory scans, SD
writes, `nflasha23`, or firmware installation.

## 8. Results (appended after the run)

Run on 2026-11-29 with the owner's explicit go-ahead. **The install wrote and verified cleanly; the
installed daemon did not come up; the install was rolled back and the camera restored.**

### 8.1 Install: all three writes verified (receipt `native-usb-debug-deploy-ilce_6100-20261129-021535`)

`tools/setup_usb_debugger.py --allow-unverified-target` ran end to end. `[0/4]` primed the `libusb1`
backend, `[1/4]` identified `ILCE-6100 (code=0032851510, FW=1.00)`, `[2/4]` found both payloads
present, `[3/4]` entered Senser, passed the compatibility check against the `ilce_6100` spec, and made
exactly the three section-6 writes, each read back:

| Order | Path | Bytes | Read-back |
| --- | --- | --- | --- |
| 1 | `/setting/a6400_usb_debugd.elf` | 11,384 | `readback_verified: true` (SHA `c5bb9c14…`) |
| 2 | `/setting/usb_debug_launcher.so` | 6,284 | `readback_verified: true` (SHA `a6f368cc…`) |
| 3 | `/etc/ld.so.preload` | 31 | created; before 0 B, after `/setting/usb_debug_launcher.so\n` |

Manifest `state: deployed_and_verified`, `preload_verified: true`, `preload_existed_before: false`.
**This confirms `/setting` is writable on this body** (previously only inferred from E9104) and that
the Senser WRITE/READ round trip over WinUSB + libusb 1.0 works for these transfer sizes. The owner
power-cycled the camera on request before the runtime checks.

### 8.2 Runtime: the daemon does not answer (the unproven-runtime risk realized)

After the power cycle, with the camera re-enumerated normally in Mass Storage (`054C:0D12`, status
OK), both debugger commands failed identically at the SCSI layer:

| Command | Result |
| --- | --- |
| `tools/camera_debugger.py info` | `Debugger: Mass storage error: Sense 0x5 0x20 0x0` |
| `tools/camera_debugger.py usb-state` | `Mass storage error: Sense 0x5 0x20 0x0` |

Sense `0x5 0x20 0x0` is ILLEGAL REQUEST / INVALID COMMAND OPCODE: the camera's MSC endpoint received
the feature-`0x23` external command and **rejected the opcode**, i.e. the debugger transport is not
registered. The client reached the camera (a SCSI-level rejection, not a "no device" error), so this
is the daemon not serving, not a host/backend fault. **The files landing and reading back did not make
them execute** — exactly the risk flagged in sections 3 and 9 and the reason the target was labelled
`qualified_offline` rather than `verified`. The result stands as evidence that the a6400 payloads do
**not** bring the debugger up on an ILCE-6100 as-is.

No camera-side diagnosis was attempted: reading `/proc`, process maps or the launcher's state needs
the debugger that is not answering, and the deeper probes (`/dev/mem`, memory scans) are excluded by
the standing safety boundaries. The leading unconfirmed hypothesis is a libc/ABI mismatch — the
launcher and daemon are dynamically linked against `libc.so.6` + `/lib/ld-linux.so.3`, and the A6100
libc was never readable (E9106/E9102, error 130), so a missing or differently-versioned symbol would
make the preloaded `.so` fail to initialize in the host process without breaking boot (the body
enumerated normally throughout). Honoring of `/etc/ld.so.preload` on this body is also unconfirmed.

### 8.3 Rollback: clean (receipt `native-usb-debug-rollback-20261129-035316`)

Because the install achieved nothing on the runtime side and a silently-failing preload is not a state
to leave on the body, the tested rollback was run at the owner's instruction:

```powershell
.\.venv-debugger\Scripts\python.exe -m tools.rollback_native_usb_debugger `
    --receipt artifacts\hardware\native-usb-debug-deploy-ilce_6100-20261129-021535 --confirm-service-mode
```

| Order | Path | Action | State |
| --- | --- | --- | --- |
| 1 | `/etc/ld.so.preload` | delete (did not exist before install) | removed (was 31 B) |
| 2 | `/setting/usb_debug_launcher.so` | delete | removed (6,284 B, SHA `a6f368cc…` read first) |
| 3 | `/setting/a6400_usb_debugd.elf` | delete | removed (11,384 B, SHA `c5bb9c14…` read first) |

Manifest `state: completed`, `stopped_at: null`, no `verification_failed`. The preload was **deleted**
(not restored) because the receipt recorded `preload_existed_before_install: false`, matching E9106.
Each delete was confirmed by a follow-up read returning Senser error 130. The camera is back to its
pre-install file state; no `/setting/a6400_usb_debugd.elf`, no `/setting/usb_debug_launcher.so`, no
`/etc/ld.so.preload`.

### 8.4 Net

The install path, the compatibility gate, the WinUSB/libusb-1.0 Senser route, and the rollback are all
proven on hardware. The one thing still unproven — that the debugger payloads execute on this body —
was tested and **failed**: the daemon never registered feature `0x23`. The `qualified_offline` label
is correct and stays. No partition images were obtained, so Stage C4 and QEMU input prep remain blocked
on a working camera-side read path.

## 9. Assumptions, open items and next boundary

- **Unproven:** that the a6400 payloads run on an ILCE-6100. Digest equality covers the USB command
  ABI only. The A6100 libc was never read.
- `/setting` writability on this body is inferred from E9104's `/setting/mlv2_sd_boot.sh`, not
  observed in a Senser write. `/usr` is known **not** writable (E9102, error 130).
- The A6100 partition map is still unknown, so the port plan's open question - whether `nflasha23` is
  the last partition, which decides if excluding it is compatible with
  `qemu_boot_inputs_a6100.prepare`'s zero-fill fallback - **cannot be answered yet**. Map frontier
  F01 stays open.
- Host facts (driver bindings, backend behaviour) are from this PC only.
- **Runtime result (section 8):** the install verified but the daemon did **not** register feature
  `0x23` (`Sense 0x5 0x20 0x0`); the install was rolled back. The a6400 payloads do not run on an
  ILCE-6100 as-is. Getting a camera-side read path now requires either a debugger build linked for
  this body's libc (which first needs the A6100 `libc.so.6`/`ld-linux.so.3`, so far unreadable over
  Senser) or a different bootstrap. This is where the work stops pending a decision.
- **Next boundary:** not another blind install of the same binaries. The open question is whether the
  A6100 libc and loader can be obtained at all (every prior path returned 0 bytes or error 130); until
  the payloads can be shown to link against this body's libc, Stage C4 (`cat /proc/partitions`,
  `/proc/mounts`, `ls -la /dev/nflasha*`, `/proc/uptime`) stays blocked and map frontier F01 stays
  open.
