# E9106 - ILCE-6100 read-only Senser onboarding run and native-debugger driver compatibility

- **Date:** 2026-11-28 (host local time, one camera session about 19:25).
- **Scope:** one physical ILCE-6100 (FW 1.00, model code `0032851510`), Windows host, USB only. One
  read-only onboarding collection through Sony's Senser service mode, plus offline comparison of the two
  pulled driver files with the verified ILCE-6400 debugger baseline. **No file was written to the camera.**
  No debugger was installed, no partition was read, no `/dev/mem`, SD or flash access occurred.
- **Authorization:** the owner approved exactly one `setup_usb_debugger --check-only` run, including the
  Senser service-mode entry (a mode switch), and performed all Windows driver changes themselves.
- **Related:** E9101-E9105 (A6100 offline work), E0707 (A6100 fetch set), E0668 (service-mode driver
  staging precedent), `docs/NATIVE_USB_DEBUGGER.md`.

## 1. Result

| Item | Observation |
| --- | --- |
| Identity (MSC step) | `ILCE-6100`, code `0032851510`, firmware `1.00` |
| Service-mode entry | The camera switched, a `054C:0336` device appeared and Senser authentication succeeded |
| Files read | `/etc/ld.so.preload`, `/usr/kmod/usb_extcmd.ko`, `/usr/lib/libusbcmd.so`, `/lib/libc.so.6` or `/lib/libc.so`, six `/proc` files |
| `usb_extcmd.ko` | 14,808 B, SHA-256 `901cc939ed5407ef93e02799abedb9f717189c34e733d56d935ec33b3483a23d`; metadata-normalized SHA-256 `9d7c97bdb8015cde3882d39379a18ebb2b0678ba5b517e50e620a5f54019d0d8`, equal to the verified ILCE-6400 2.00 baseline; exact SHA differs from the 6400 file (metadata only) |
| `libusbcmd.so` | 15,996 B, SHA-256 `9f2dd49dfae785aad9fbc1abf53c6d4179b8540c3e68ee1ca06eb2497bb71644`, byte-identical to the verified 6400 2.00 updater variant |
| `/etc/ld.so.preload` | Absent on the camera (Senser error 130, recorded as empty; `preload_existed: false`) |
| `libc` | Not obtained: Senser file control error 130 for both paths tried. The A6100 libc identity is **not** established |
| `/proc/*` | Not obtained: all six reads returned 0 bytes with no error (procfs files report size 0 to a size-based read). **`/proc/partitions` and `/proc/mounts` remain unread; map frontier F01 is not closed** |
| Offline verdict | `verify_camera_debugger_compatibility` with an in-memory candidate spec (the `ilce_6400` spec with the A6100's own exact SHA): `compatible: true`, `libusbcmd_match`, `usb_extcmd_match` |
| Camera afterwards | Host enumerates `054C:0D12` again, Present, status OK. Camera screen state, `/proc/uptime` and debugger responsiveness were **not** measured (no debugger exists on this body) |

Bundle: `artifacts/onboarding/ILCE-6100-FW1.00-20261128-192524.zip`, 16,213 B, SHA-256
`4db4fbcd28152dbef45ae94d5f0f88bdc1768cd280831d2a383bbb5d06fd2b8f`, extracted unmodified to
`artifacts/onboarding/extracted-20261128-192524/`. Copies of the two driver files with `SHA256SUMS` are in
`artifacts/hardware/ilce-6100-1.00-pull/`. Console receipt:
`artifacts/hardware/a6100-onboarding-check-only-20261128-192521.log`. All are git-ignored.

## 2. Inputs and tool identities

| Item | Identity |
| --- | --- |
| Host | Windows 10 Pro 10.0.19045; Python 3.15.1 in the git-ignored `.venv-debugger` |
| Tool | `tools/setup_usb_debugger.py` at repository commit `f042348` (working tree had one unrelated uncommitted change, `tools/native_camera/mlv2/build_wsl.sh`) |
| PMCA | `.cache/Sony-PMCA-RE` fetched by `ensure_pmca_on_path`; its commit was **not recorded** (assumption: the `master.zip` archive named in `usb_debugger_compat.PMCA_ARCHIVE_URL`) |
| Python packages | `pyusb`, `libusb-package`, `axmlparserpy==0.0.4`, `asn1crypto`, `tlslite-ng`, `PyYAML`, `pycryptodomex`, `pyelftools`, `pywin32`, `comtypes` |
| Backend | pyusb default backend = `libusb0` (`C:\Windows\System32\libusb0.dll`, libusb-win32 1.4.0.0) |
| Baseline constants | `VERIFIED_USB_EXTCMD_*`, `VERIFIED_LIBUSBCMD_*` in `src/a6400/targets/usb_debugger_compat.py` |

## 3. Host driver preparation (owner actions, before any camera request)

The unmodified tool lists only libusb-win32-bound devices on this host (pyusb falls back to `libusb0`),
so both camera IDs were bound to libusb-win32 with Zadig.

| Step | Outcome |
| --- | --- |
| `054C:0D12` (Mass Storage) to libusb-win32 | `oem154.inf`, provider libusb-win32 1.4.0.0 (2024-02-21), `AddService = libusb0`; registry `Service=libusb0`. Older WinUSB package `oem91.inf` (libwdi, 2012) remains staged and ranks lower |
| `054C:0336` (service mode) pre-staged | `oem120.inf`, libusb-win32 1.4.0.0, `AddService = libusb0`, from a Zadig preset (`[device] Description / VID = 0x054C / PID = 0x0336`) |
| Host check before the run | pyusb default backend and PMCA `libusb-MSC` both listed `054C:0D12` (class 8, subclass 6, protocol 0x50); descriptor reads only |
| During the run | Windows bound the service-mode device to libusb-win32 on the pre-staged package (`ILCE-6100 Senser (service mode)`, same USB port) |

### Failed or wrong attempts (kept)

1. First `0336` attempt installed `oem153.inf` = `libusb-win32_generic_device.inf`, hardware ID
   `USB\MS_COMP_LIBUSB0` (WCID generic package). It contains no `VID_054C&PID_0336` and cannot match the camera.
   It is still in the driver store and unused.
2. Second attempt installed a **WinUSB** package for `0336` (`oem120.inf`, libwdi 2012): the libusb-win32
   choice was not selected in Zadig. Zadig reports "installed successfully" for either driver. Verify the
   INF (`AddService`) instead of trusting the message.
3. Uninstalling the stale hidden `0336` device with "delete the driver software" removed the libusb-win32
   `0D12` package, because the stale entry named `oem120.inf` and that number then belonged to the `0D12`
   package. Driver packages must be identified by hardware ID and content, not by `oemNN.inf` name; the
   `0D12` binding was recreated afterwards (`oem154.inf`).

## 4. Operations performed on the camera

Exact command (from the repository root; equivalent to `scripts\setup_usb_debugger.bat --check-only`, run
directly to avoid the script's trailing `pause`):

```powershell
.\.venv-debugger\Scripts\python.exe -W ignore tools\setup_usb_debugger.py --check-only
```

Serviced requests, all read-only: MSC inquiry and model/identity query; Senser authentication; the switch to
service mode; `FileControl` reads of the files listed in section 1 (the tool's `read_preload_safe`,
`readFile`, and `ONBOARDING_PROC_FILES`); the tool's Senser STOP. The tool printed "No files were modified on
your camera." No retry was needed or made. No second run was started.

## 5. Observation, stop condition and cleanup

- Stop: the tool completed its onboarding branch (no `ilce_6100` spec is registered, so
  `outcome['branch'] = 'onboarding'`) and exited 0.
- Normal USB enumeration returned on its own after the run: `054C:0D12` Present, status OK. Whether the STOP
  was acknowledged was not observed separately; recovery by power cycle was not needed.
- Nothing was installed on the camera; no helper to clean up.

## 6. Assumptions and caveats

- **Inference, not observation:** byte-identical `libusbcmd.so` and a metadata-normalized-equal
  `usb_extcmd.ko` make the debugger's USB command ABI the same as on the verified ILCE-6400 2.00. The
  A6100 kernel (build 2021-04-06, E0707) and `libc` were not compared in this run.
- The A6100 debugger payloads are the existing ILCE-6400 binaries; their behaviour on this body has not been
  observed.
- `/proc` and block-device reads through Senser FF01 return nothing useful; whether FF01 can read device
  nodes was not tested.
- Host-side facts (driver ranking, registry service names) are from this PC only.

## 7. Repeatability and next boundary

Repeat: bind `054C:0D12` and `054C:0336` to libusb-win32 (verify the INFs), confirm pyusb lists the camera,
run the command above once. Expect the same two SHA-256 values.

**Next boundary (not authorized by this record):** installing the native debugger. The installer writes
`/setting/a6400_usb_debugd.elf`, `/setting/usb_debug_launcher.so`, and creates/edits `/etc/ld.so.preload`,
and the result is a persistent **root USB server with arbitrary shell, file and process-memory access**
(`docs/NATIVE_USB_DEBUGGER.md`, "Deployment and approval boundary"). It needs the owner's explicit approval,
a written rollback (restore the absent `/etc/ld.so.preload` by removing only this launcher's line or the file;
remove the two `/setting` files; `/setting/disable_usb_debug` suppresses launches), and registering an
`ilce_6100` `DebuggerTargetSpec` with `qualification: "reference"` plus a deploy gate, because no deploy path
currently checks a spec's qualification level. Until then the A6100 stays unregistered and this tool keeps
taking its read-only onboarding branch.
