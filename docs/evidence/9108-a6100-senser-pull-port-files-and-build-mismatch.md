# E9108 - Read-only Senser pull of the ILCE-6100 Open Gate port files; this body's build differs from the E9101 dump

- **Date:** 2026-11-28 (host local time 21:01-21:17; UTC 2026-11-29 05:01-05:17).
- **Scope:** one physical ILCE-6100 (FW 1.00, model code `0032851510`), Windows host, USB only. Three
  owner-approved read-only Senser sessions with the new collector `tools/research/a6100_senser_pull.py`.
  **No file was written to the camera.** No debugger, partition read, `/dev/mem`, SD or flash access.
- **Related:** E9106 (same body, onboarding run and libusb-win32 setup), E9101-E9105 (A6100 work on a
  different dump), E0756 (updater/camera library mismatch on the 6400), E0668 (WinUSB service-mode staging).

## 1. Result

Session 3 pulled all five allowlisted files, complete:

| Camera path | Bytes | SHA-256 |
| --- | ---: | --- |
| `/usr/kmod/usb_extcmd.ko` (control) | 14,808 | `901cc939ed5407ef93e02799abedb9f717189c34e733d56d935ec33b3483a23d` (same as E9106) |
| `/usr/lib/viewUnified2.so` | 11,535,120 | `6fc9461a07832c3ea1e62f1590f47f406042a89f653e33feed592c01dd61077d` |
| `/usr/lib/libmpr.so` | 12,740,320 | `fed70e6c7c81fdbeea3dbb3dee9329acf17a129d860e8e12f716317678027711` |
| `/system/av-cam.bin` | 16,674,456 | `865f104d4f0e88830e29eae75874d635573694ca096f5616bb9e69858010bc54` |
| `/usr/lib/libObj.so` | 20,864,260 | `44b48bb148b9f528733b1916ec389e217cfd6987a241aabf1b0e34ddd46e90f2` |

Structure checks (offline, `pyelftools`): each shared library's section-header table ends exactly at the
end of the file and every program segment lies inside it, so none is truncated. The three libraries carry
`.comment` `GCC: (20170414 (Sony CE Linux 8.2.5.7)) 4.5.1`. `av-cam.bin` starts with a branch, `ORIL`,
version 4 and entry VA `0x635C6044` (link base `0x635C6000`). About 72 MB moved in about 3.8 s.

**This body's build is not the E9101 dump.** E9101 recorded `av-cam.bin` 16,803,048 B (`58b2118d...`) and
`lib/viewUnified2.so` 11,535,076 B (`7bb0f245...`) for "ILCE-6100 Ver.1.00, the JP build in the dump"
(E9102). This camera also reports FW 1.00, but both files differ in size and hash. Inference, not
established: a different regional build of 1.00. Consequence: A6100 addresses derived in E9101-E9105 are
leads for this body, not facts; every site must be re-derived from the files above.

## 2. Sessions

| # | Host USB path | Outcome |
| --- | --- | --- |
| 1 | libusb-win32 (`libusb0.dll`), pyusb default backend; no control file | First read (`viewUnified2.so`) failed after 0.12 s with an exception with no message; collector recorded only `str(exc)`; stopped, nothing pulled |
| 2 | same, control file first, exception type and traceback recorded | Control read OK (same SHA as E9106); `viewUnified2.so` failed inside `SonySenserDevice.sendSenserPacket` -> `_readAll` (`pmca/usb/sony.py` line 868), i.e. after the reply header, on a bulk data read: `libusb0-dll:err [_usb_reap_async] reaping request failed, win error: A device attached to the system is not functioning.` (`GenericUsbException`) |
| 3 | WinUSB on both IDs; collector registers `libusb_package.get_libusb1_backend()` before PMCA enumerates | All five files pulled; state `completed` |

After each session the host enumerated `054C:0D12` again (Present, status OK) without a power cycle. Camera
screen state and uptime were not measured.

Inference about sessions 1-2: small replies (E9106, under 16 KB) work on libusb-win32, but the 32 KiB bulk
reads PMCA issues for a large FileControl reply fail there; the same reads work on WinUSB with libusb 1.0.
Not isolated further (for example, which transfer size first fails).

## 3. Inputs and tool identities

| Item | Identity |
| --- | --- |
| Collector | `tools/research/a6100_senser_pull.py`; SHA-256 per session: `3eb3def6...7f70` (1), `92f2b362...cb13` (2), `0a7edf472a1221770ccd10648bae4f94eea585353e01dc8cea67b1d55b98fe32` (3, committed version) |
| Tests | `tests/test_a6100_senser_pull.py`, 6 tests, fake camera, no USB |
| PMCA | `.cache/Sony-PMCA-RE` (commit not recorded, as in E9106) |
| Host | Windows 10 Pro 10.0.19045, Python 3.15.1 (`.venv-debugger`), `pyusb`, `libusb-package` |
| Receipts (git-ignored) | `artifacts/hardware/ilce-6100-1.00-port-pull-20261128-{210126,210509,211724}/` (`manifest.json`, `SHA256SUMS`, files) and `artifacts/hardware/a6100-port-pull-*.log` |

Command (sessions 2-3; session 1 had no control file):

```powershell
.\.venv-debugger\Scripts\python.exe -W ignore -m tools.research.a6100_senser_pull --confirm-service-mode
```

Collector boundaries: fixed allowlist of five paths; the Senser callback receives a proxy exposing only
`readFile`; model must read `ILCE-6100` before service-mode entry; Senser error 130 is recorded as absent
and the next path is tried; any other error stops the session without retry; output goes to a new
directory with `SHA256SUMS` and `manifest.json`. Paths were inferred from the ILCE-6100A 1.01 package
(`0100_config/mount.conf`: `nflasha3` -> `/system`, `nflasha15` -> `/usr`) and E9101's file names.

## 4. Host driver changes between sessions 2 and 3 (owner actions)

1. Zadig: `054C:0D12` -> WinUSB (`oem155.inf`, libwdi); `054C:0336` staged as WinUSB (`oem156.inf`).
2. The libusb-win32 packages for the camera outranked WinUSB on driver date (2024 against 2012), so the
   owner removed them: `pnputil /delete-driver oem120.inf /uninstall /force` (PID 0336) and
   `pnputil /delete-driver oem154.inf /uninstall /force` (PID 0D12).
3. The stale non-present `0336` device node still named `Service=libusb0`; the owner removed it with
   `pnputil /remove-device "USB\VID_054C&PID_0336\<instance>"`.
4. Before session 3: driver store held only WinUSB packages for both IDs (`oem155`, `oem91`, `oem156`);
   PMCA `libusb-MSC` listed `054C:0D12` through the libusb 1.0 backend (descriptor reads only).

This reverses E9106's libusb-win32 choice for this purpose; E9106's own results are unchanged.

## 5. Assumptions and caveats

- Camera paths are inferred; all five existed (no error 130).
- Files are byte copies of what Senser FileControl returned; no independent second read was made, so
  read-to-read repeatability is shown only for the control file.
- The regional-build explanation for the mismatch with E9101 is an inference.

## 6. Repeatability and next boundary

Repeat: WinUSB on both IDs (no libusb-win32 package for the camera left in the store), then the command
above. Expect the hashes in section 1. Next boundary: map every Open Gate site (`mods/open_gate`, the
`ilce_6400a` build) onto these five files offline, then Unicorn runs against them. QEMU of this build still
needs raw partitions, which this route does not provide.
