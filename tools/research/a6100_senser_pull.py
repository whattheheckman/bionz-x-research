"""Read-only Senser pull of four fixed ILCE-6100 files for the Open Gate port.

Opt-in live tool. It identifies the camera in Mass Storage mode, enters Senser service mode through the
pinned Sony-PMCA-RE protocol (the same entry ``tools/setup_usb_debugger.py --check-only`` uses, E9106),
reads a fixed allowlist of files with FileControl READ, and writes them with SHA-256 receipts to a new
local directory. It never writes or deletes anything on the camera: the callback only receives a proxy
that exposes ``readFile``.

Boundaries:
  * Only the paths in ``PULL_PATHS`` are requested, smallest expected size first.
  * Senser error 130 (path absent) is recorded and the next path is tried; any other error stops the
    session, keeping what was already pulled. Nothing is retried.
  * The model must read ``ILCE-6100``; any other body is refused before service mode is entered.
  * Entering service mode is a camera mode switch; ``--confirm-service-mode`` is required.

Usage (repository root):  python -m tools.research.a6100_senser_pull --confirm-service-mode
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import traceback
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EXPECTED_MODEL = 'ILCE-6100'
# Camera paths inferred from the ILCE-6100A 1.01 package layout (nflasha3 -> /system, nflasha15 -> /usr,
# 0100_config/mount.conf) and the A6100 dump file names in E9101. Ordered by the 6100A file sizes.
PULL_PATHS = (
    '/usr/kmod/usb_extcmd.ko',   # control: 14,808 B, read successfully in E9106
    '/usr/lib/viewUnified2.so',  # 6100A: 11,535,984 B
    '/usr/lib/libmpr.so',        # 6100A: 12,666,664 B
    '/system/av-cam.bin',        # 6100A: 16,822,508 B
    '/usr/lib/libObj.so',        # 6100A: 20,736,872 B
)
# Second fixed allowlist: the Mod Loader v2 files not pulled by the "port" set (E9103 layout checks the
# libtestcmd.so code cave and pins im.elf). Paths from the ILCE-6100A 1.01 package (/usr = nflasha15).
LOADER_PATHS = (
    '/usr/kmod/usb_extcmd.ko',   # control: 14,808 B, read successfully in E9106 and E9108
    '/usr/lib/libtestcmd.so',    # 6100A: 10,128 B
    '/usr/bin/im.elf',           # 6100A: 23,240 B
)
# Third fixed allowlist: the Jiritsu service libraries, to qualify a Jiritsu RAM-chunk partition reader for
# this body offline (E0554/E0643 route). nflasha15 holds them in /lib, mounted at /usr (E0406 on the 6400 2.00).
JIRITSU_PATHS = (
    '/usr/kmod/usb_extcmd.ko',   # control: 14,808 B
    '/usr/lib/libWlanAdjust.so', # 6100A: 55,996 B (Jiritsu adjust handler; error 130 if absent)
    '/usr/lib/libJiritsu.so',    # 6100A: 166,664 B
    '/usr/lib/libsencore.so',    # 6100A: 346,252 B
)
PULL_SETS = {'port': PULL_PATHS, 'loader': LOADER_PATHS, 'jiritsu': JIRITSU_PATHS}
ABSENT_MARKER = 'Senser file control error 130'


class ReadOnlyCamera:
    """Expose only ``readFile`` of a Senser camera object."""

    def __init__(self, cam):
        self._read = cam.readFile

    def readFile(self, path: str) -> bytes:  # noqa: N802 (PMCA naming)
        return self._read(path)


def register_libusb1_backend() -> str:
    """Make pyusb use the bundled libusb 1.0 DLL (WinUSB-bound devices) before PMCA enumerates.

    Without this, pyusb on this host falls back to libusb-win32's libusb0.dll, whose 32 KiB bulk reads
    of a large FileControl reply failed with "A device attached to the system is not functioning".

    Delegates to the shared helper so the installer and this puller select the same backend.
    """
    from tools.usb_backend import register_libusb1_backend as _register
    return _register(required=True)


def _local_name(remote: str) -> str:
    return remote.strip('/').replace('/', '__')


def collect(cam, out_dir: Path, paths: tuple[str, ...] = PULL_PATHS,
            clock: Callable[[], str] | None = None) -> dict:
    """Pull ``paths`` through ``cam.readFile`` into ``out_dir``; return the per-path report."""
    now = clock or (lambda: datetime.now(timezone.utc).isoformat())
    results = []
    stopped = None
    for remote in paths:
        entry = {'path': remote, 'started': now()}
        try:
            data = cam.readFile(remote)
        except Exception as exc:  # PMCA raises plain Exceptions and message-less GenericUsbException
            entry.update(finished=now(), error=str(exc), error_type=type(exc).__name__,
                         traceback=traceback.format_exc(limit=8))
            if ABSENT_MARKER in str(exc):
                entry['state'] = 'absent'
                results.append(entry)
                continue
            entry['state'] = 'error'
            results.append(entry)
            stopped = remote
            break
        local = out_dir / _local_name(remote)
        with local.open('xb') as handle:
            handle.write(data)
        entry.update(finished=now(), state='pulled', file=local.name, bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest())
        results.append(entry)
    return {'results': results, 'stopped_at': stopped}


def _write_receipts(out_dir: Path, manifest: dict) -> None:
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    lines = [f"{r['sha256']}  {r['file']}" for r in manifest.get('results', []) if r.get('state') == 'pulled']
    (out_dir / 'SHA256SUMS').write_text(''.join(line + '\n' for line in lines), encoding='ascii')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--confirm-service-mode', action='store_true',
                        help='Required: permit the Senser service-mode entry (a camera mode switch).')
    parser.add_argument('--set', dest='pull_set', choices=sorted(PULL_SETS), default='port',
                        help='Fixed allowlist to read (default: port).')
    parser.add_argument('--output', type=Path, default=None,
                        help='New output directory (default artifacts/hardware/ilce-6100-1.00-<set>-pull-<time>).')
    args = parser.parse_args(argv)
    paths = PULL_SETS[args.pull_set]

    if not args.confirm_service_mode:
        print('Refusing: this enters Senser service mode on the camera. It would read only:')
        for remote in paths:
            print(f'  {remote}')
        print('Re-run with --confirm-service-mode after the owner has approved this session.')
        return 2

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    out_dir = args.output or ROOT / 'artifacts/hardware' / f'ilce-6100-1.00-{args.pull_set}-pull-{stamp}'
    out_dir.mkdir(parents=True, exist_ok=False)

    from tools.setup_usb_debugger import detect_msc_camera, ensure_pmca_on_path
    ensure_pmca_on_path(ROOT)
    usb_backend = register_libusb1_backend()
    from pmca.commands.usb import senserShellCommand

    manifest = {
        'tool': 'tools/research/a6100_senser_pull.py',
        'tool_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'started': datetime.now(timezone.utc).isoformat(),
        'pull_set': args.pull_set,
        'paths_requested': list(paths),
        'camera_writes': 'none (read-only proxy; FileControl READ only)',
        'usb_backend': usb_backend,
    }
    identity = detect_msc_camera()
    manifest['identity'] = identity
    print(f"Detected: {identity['model_name']} (code={identity['model_code']}, FW={identity['firmware_version']})")
    if identity['model_name'] != EXPECTED_MODEL:
        manifest['state'] = 'refused_wrong_model'
        _write_receipts(out_dir, manifest)
        print(f'Refusing: expected {EXPECTED_MODEL}. No service-mode entry was made.')
        return 2

    state: dict[str, object] = {'report': None}

    def on_senser(cam) -> None:
        state['report'] = collect(ReadOnlyCamera(cam), out_dir, paths)

    senserShellCommand(driverName='libusb', complete=on_senser)
    manifest['finished'] = datetime.now(timezone.utc).isoformat()
    report = state['report']
    if report is None:
        manifest['state'] = 'senser_session_not_completed'
        _write_receipts(out_dir, manifest)
        print('Senser session did not complete; nothing was pulled.')
        print(out_dir)
        return 1
    manifest.update(report)
    manifest['state'] = 'stopped_on_error' if report['stopped_at'] else 'completed'
    _write_receipts(out_dir, manifest)
    for r in report['results']:
        detail = (f"{r['bytes']} B  {r['sha256']}" if r['state'] == 'pulled'
                  else f"{r.get('error_type', '')}: {r.get('error', '')}")
        print(f"  {r['state']:<8} {r['path']}  {detail}")
    print(out_dir)
    return 0 if not report['stopped_at'] else 1


if __name__ == '__main__':
    sys.exit(main())
