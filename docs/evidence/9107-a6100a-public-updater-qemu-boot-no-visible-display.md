# E9107 - ILCE-6100A 1.01 public updater boots on QEMU `sony-a6100`; no display output was visible

- **Date:** 2026-11-28/29 (two local runs, WSL2 Ubuntu 26.04).
- **Scope:** strictly offline. No camera, USB or debugger. All firmware bytes come from Sony's public
  `Update_ILCE6100AV101.exe`; nothing is committed. No guest code or firmware byte was patched.
- **Why:** the user's ILCE-6100 (FW 1.00) has no public updater (E9102). This run tests whether the sibling
  ILCE-6100A 1.01 package can serve as a no-camera QEMU stepping stone. It is a different build (kernel
  generation 8.2.7.6 against the A6100's Sony CE Linux 8.2.6.0, E0707 C14), so nothing here is evidence
  about the ILCE-6100 FW 1.00 build.

## 1. Result

| Item | Result |
| --- | --- |
| Inputs | Built by `tools/research/qemu_packaged_inputs.py` from the unpacked updater with no tool change |
| Headless boot (200 s limit) | Kernel, `VFS: Mounted root (ext2)`, `LIRO (liro) rev:4-MUSASHI`, `start entry_main` / `end entry_main`, `===== DMP_2D_Initialize : 0`, BusyBox 1.34.1 `ash` |
| **Rear panel (user observation)** | **No display output was visible in the browser panel at any point during the run.** |
| VPH programming (QEMU log, both runs) | Overlay channel `ch53` programmed with 480 lines, `lb=0x500`, alternating between bases `0x23a80000` and `0x23b16000` (the OSD A/B surfaces named in E9006). Live-view channel `ch51` stays `base=0x00000000`; the log reports `YUV layer still off` at vsync 600 and 3600 |

So the firmware programs and flips the OSD planes, but the panel showed nothing. The observation (blank
panel) and the log (OSD planes programmed) are both recorded; they are not reconciled here.

## 2. Inputs and tool identities

| Item | Bytes | SHA-256 |
| --- | ---: | --- |
| `Update_ILCE6100AV101.exe` (matches E0477) | 324,179,144 | `06c161db9be9d95802f035e390d0c457d439ac973120bd303c70ce6313388dc6` |
| restored cabinet `Update_ILCE6100AV101.cab` (PackMan, inverted `MSCF` at `0x71A2C`) | 323,703,008 | not recorded |
| `FirmwareData_ILCE6100AV101.dat` (only member extracted) | 320,306,616 | `02ed50be1502e745e452dbbcb78959302fd44da590289d3fd6d1539de4f46120` |
| `emmc.img` (constructed) | | `8a79d88ac918e13b69947968ae11befb9deb790a350e5273dc355ee2cd7d9057` |
| `nflasha3-Image` (kernel) | | `51c1289c9cd698aa570935aa824fe2ebe67230a79ae34c2b413aaef9b3649b87` (the `vmlinux.bin` the `ilce_6100` profile cites from E0482) |
| `nflasha3-initrd` | | `f5935d24281159cb532a29f0eb647ff5c5f1dd912ab078bd162e5231f176a5fb` |
| `av-cam.bin` | 16,822,508 | `c8215ea6fe9e79f31eac3f3bca4e2f18143095903d2f7de2511c85f86b5fb0bd` |
| `setting.tar` | | `5afe8c5e33514d8ffc4900bf3c5ca1a532136bc2a83740ee5b9fe93146cc0d41` |
| `submicro-frames-packaged.bin` | 384 | `1b011f8e66476f346d6b51a10f3ec4b36bcfa9dfecdcf44ad9a97309348002b4` |
| `submicro-frames-powered.bin` (slot B set to powered, E0651/E0665 method) | 384 | `dd6a60ac8dfc97df9d9677ec4c38501b953b1d047d0abf65f852fcac663bf808` |

Tools: `tools/research/sony_updater_payload.py`; Windows `expand.exe` (`-F:FirmwareData_ILCE6100AV101.dat`
only); `ma1co/fwtool.py` at `cdba742b73eed5981480c326aeb30033aabf0223`; `qemu_packaged_inputs.py`; QEMU
11.1.3 (`005c61c0`) with the repository patch and overlay, built in WSL2 Ubuntu 26.04; repository commit
`f042348` (plus uncommitted `-std=gnu11` change in `tools/native_camera/mlv2/build_wsl.sh`, not used here).

Partition origins reported by the builder: nflasha3, 5, 7 and 15 packaged; nflasha2, 10 and 18 constructed
FAT from `0800_appli`; nflasha1, 6, 11, 12, 13 and 17 constructed empty FAT; nflasha4, 16 and 23
zero-filled (not carried by the updater). `ulogio.bin` comes from the package's own `0800_appli/setting`.

## 3. Commands

```powershell
.\.venv-debugger\Scripts\python.exe -I tools\research\sony_updater_payload.py firmware\Update_ILCE6100AV101.exe artifacts\analysis\e1-a6100a-qualification\payload
& "$env:SystemRoot\System32\expand.exe" '-F:FirmwareData_ILCE6100AV101.dat' artifacts\analysis\e1-a6100a-qualification\payload\Update_ILCE6100AV101.cab artifacts\analysis\e1-a6100a-qualification\cabinet
.\.venv-debugger\Scripts\python.exe fwtool.py\fwtool.py unpack -f artifacts\analysis\e1-a6100a-qualification\cabinet\FirmwareData_ILCE6100AV101.dat -o firmware\extracted_a6100a_v101
```

```bash
python3 -I tools/research/qemu_packaged_inputs.py firmware/extracted_a6100a_v101/firmware.tar_unpacked artifacts/qemu-a6100a/inputs-v101
# inputs copied to a WSL-native directory (sparse) to avoid the /mnt/c bridge, then:
A6400_PACKAGED_DATA_DIR=<inputs> MACHINE_NAME=sony-a6100 ULOGIO= EVSEL_LATE_US=500 \
SUBMICRO_FRAMES=<inputs>/submicro-frames-powered.bin \
SUBMICRO_FRAMES_SHA=dd6a60ac8dfc97df9d9677ec4c38501b953b1d047d0abf65f852fcac663bf808 \
TIMEOUT=200 bash emulators/qemu-a6400/run.sh            # headless run
# panel run: same environment (no TIMEOUT), then
python3 -u emulators/qemu-a6400/tools/rear_panel.py --port 8640 --camera-model ilce_6100 --log <log>
```

## 4. Observations and errors

- Both runs reach the milestones in section 1. The headless run was ended by the 200 s timeout; the
  panel run was ended by the user.
- Errors logged in both runs: `/usr/kmod/sata_drv.ko` and `msen_drv.ko` cannot be opened (also absent in
  E0665); `mount_partition ... failed errno(6)` for rootfs, `/usr` and `/system`, each followed by the
  "trying no-compress" / "trying vfat" fallback after which boot continued; early eMMC response timeouts
  (`AL_SDHCI_EMMC ... Response Timeout`) and `cxd900x0_update_crdm: CRCDC timeout:addr=f2a31000`. These were
  not compared against a known-good A6100 log.
- The same `run.sh` packaged route with `MACHINE_NAME=sony-a6400a` reached the same software milestones on
  the ILCE-6400A 1.01 updater on this host, where `ch51` was programmed (`lb=0x400`, 570 lines).

## 5. Assumptions and caveats

- **Inference, not tested:** the blank panel may mean the OSD surfaces hold transparent or empty content
  (compare AGENTS.MD L3 note: OSD A/B frames stay transparent while `DefRootView` waits for producers), or
  that the panel does not composite `ch53` alone without `ch51`. Neither was checked.
- The `sony-a6100` board model and the sub-micro frames are a6400-derived (`qemu_boot_inputs_a6100`
  limitations); 6100A-specific peripherals are not established.
- Updater-built inputs are not camera captures. The panel's `--loader` refuses them, so mods cannot be
  hot-loaded on this set.

## 6. Repeatability and next boundary

Repeat with the commands above; expect the same input hashes. Next boundaries: find why the panel shows no
image although `ch53` is programmed (read the OSD surface through QMP, or run with `--diagnostic-lcd`), and,
for the A6100 port, read-only pulls of `av-cam.bin`, `libmpr.so`, `viewUnified2.so` and `libObj.so` from
the user's ILCE-6100 (E9106 route).
