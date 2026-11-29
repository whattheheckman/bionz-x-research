"""Remove a native USB debugger install from a camera, through Senser FileControl.

This is the rollback for ``tools/deploy_native_usb_debugger.py`` /
``tools/setup_usb_debugger.py`` (their ``upload_and_verify_debugger`` step). It undoes exactly the
three camera-side changes that step makes:

  1. ``/etc/ld.so.preload``  -- the launcher line is removed first, so the hook stops loading before
     its library disappears. If the deploy receipt records that the file did not exist before the
     install (``preload_existed_before: false``), the file is DELETED; otherwise the recorded
     ``ld.so.preload.before`` bytes are written back verbatim.
  2. ``/setting/usb_debug_launcher.so``  -- deleted.
  3. ``/setting/a6400_usb_debugd.elf``   -- deleted.

Order matters: the preload entry goes away first. A preload line naming a missing object is only a
warning for glibc, but it is still a state the camera should never be left in.

The "before" state is taken from the deploy receipt directory, never guessed: that directory holds
``ld.so.preload.before`` and a ``manifest.json`` with ``preload_existed_before``. Refusing without a
receipt is deliberate -- restoring invented preload bytes is worse than not running.

Boundaries:
  * Writes to the camera: this tool deletes and/or rewrites the three paths above and nothing else.
    It never touches ``/usr``, raw storage nodes, or ``/dev``.
  * Entering Senser service mode is a camera mode switch; ``--confirm-service-mode`` is required.
  * Every step is read back. A path is "removed" only once a follow-up read reports Senser error 130
    (absent); a restored preload is verified byte-for-byte. Nothing is retried.
  * Paths absent at the start are reported as ``already_absent``, not as failures, so the tool is
    safe to re-run after a partial install.

Usage (repository root):
    python -m tools.rollback_native_usb_debugger \\
        --receipt artifacts/hardware/native-usb-debug-deploy-ilce_6100-<stamp> \\
        --confirm-service-mode
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRELOAD_PATH = '/etc/ld.so.preload'
LAUNCHER_PATH = '/setting/usb_debug_launcher.so'
DAEMON_PATH = '/setting/a6400_usb_debugd.elf'
LAUNCHER_PRELOAD_LINE = b'/setting/usb_debug_launcher.so'
ABSENT_MARKER = 'Senser file control error 130'


def _is_absent(exc: Exception) -> bool:
    return ABSENT_MARKER in str(exc)


def read_optional(cam, path: str) -> tuple[bytes | None, str | None]:
    """Read ``path``; return ``(data, None)``, or ``(None, reason)`` when absent."""
    try:
        return cam.readFile(path), None
    except Exception as exc:  # PMCA raises plain Exceptions
        if _is_absent(exc):
            return None, 'absent'
        raise


def desired_preload(previous: bytes, preload_existed_before: bool) -> bytes | None:
    """Return the preload bytes to restore, or ``None`` when the file must be deleted."""
    if not preload_existed_before:
        return None
    kept = [line for line in previous.split(b'\n') if line.strip() != LAUNCHER_PRELOAD_LINE]
    restored = b'\n'.join(kept)
    return restored


def load_receipt(receipt_dir: Path) -> tuple[bytes, bool, dict]:
    """Load ``ld.so.preload.before`` and ``preload_existed_before`` from a deploy receipt."""
    manifest_path = receipt_dir / 'manifest.json'
    before_path = receipt_dir / 'ld.so.preload.before'
    if not manifest_path.is_file():
        raise FileNotFoundError(f'No manifest.json in receipt directory {receipt_dir}')
    if not before_path.is_file():
        raise FileNotFoundError(f'No ld.so.preload.before in receipt directory {receipt_dir}')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if 'preload_existed_before' not in manifest:
        raise KeyError(
            f'{manifest_path} does not record preload_existed_before; refusing to guess the '
            'pre-install state of /etc/ld.so.preload'
        )
    return before_path.read_bytes(), bool(manifest['preload_existed_before']), manifest


def rollback(cam, previous_preload: bytes, preload_existed_before: bool) -> dict:
    """Undo the debugger install on ``cam``; return a per-step report."""
    steps: list[dict] = []

    def now() -> str:
        return datetime.now(timezone.utc).isoformat()

    # Step 1: preload first, so the hook stops loading before its library is removed.
    target = desired_preload(previous_preload, preload_existed_before)
    entry: dict = {'path': PRELOAD_PATH, 'started': now()}
    current, absent = read_optional(cam, PRELOAD_PATH)
    if absent:
        entry.update(finished=now(), state='already_absent',
                     action='none (file does not exist)')
    elif target is None:
        cam.deleteFile(PRELOAD_PATH)
        after, after_absent = read_optional(cam, PRELOAD_PATH)
        entry.update(finished=now(), action='delete (did not exist before install)',
                     bytes_before=len(current or b''),
                     state='removed' if after_absent else 'verification_failed')
        if not after_absent:
            entry['still_present_bytes'] = len(after or b'')
    else:
        cam.writeFile(PRELOAD_PATH, target)
        after, after_absent = read_optional(cam, PRELOAD_PATH)
        ok = (not after_absent) and after == target
        entry.update(finished=now(), action='restore recorded bytes',
                     bytes_before=len(current or b''), bytes_after=len(target),
                     sha256_restored=hashlib.sha256(target).hexdigest(),
                     state='restored' if ok else 'verification_failed')
    steps.append(entry)
    if entry['state'] == 'verification_failed':
        return {'steps': steps, 'state': 'stopped_on_verification_failure',
                'stopped_at': PRELOAD_PATH}

    # Steps 2 and 3: the payload files.
    for path in (LAUNCHER_PATH, DAEMON_PATH):
        entry = {'path': path, 'started': now()}
        current, absent = read_optional(cam, path)
        if absent:
            entry.update(finished=now(), state='already_absent', action='none')
            steps.append(entry)
            continue
        entry['bytes_before'] = len(current or b'')
        entry['sha256_before'] = hashlib.sha256(current or b'').hexdigest()
        cam.deleteFile(path)
        _, after_absent = read_optional(cam, path)
        entry.update(finished=now(), action='delete',
                     state='removed' if after_absent else 'verification_failed')
        steps.append(entry)
        if not after_absent:
            return {'steps': steps, 'state': 'stopped_on_verification_failure',
                    'stopped_at': path}

    return {'steps': steps, 'state': 'completed', 'stopped_at': None}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--receipt', type=Path, required=True,
                        help='Deploy receipt directory holding manifest.json and ld.so.preload.before.')
    parser.add_argument('--confirm-service-mode', action='store_true',
                        help='Required: permit the Senser service-mode entry and the camera writes below.')
    parser.add_argument('--output', type=Path, default=None,
                        help='New receipt directory (default artifacts/hardware/native-usb-debug-rollback-<time>).')
    args = parser.parse_args(argv)

    previous_preload, preload_existed_before, deploy_manifest = load_receipt(args.receipt)
    target = desired_preload(previous_preload, preload_existed_before)

    if not args.confirm_service_mode:
        print('Refusing: this enters Senser service mode and WRITES to the camera. It would:')
        print(f'  {PRELOAD_PATH}: '
              + ('delete (it did not exist before the install)' if target is None
                 else f'restore {len(target)} recorded bytes'))
        print(f'  {LAUNCHER_PATH}: delete')
        print(f'  {DAEMON_PATH}: delete')
        print('Re-run with --confirm-service-mode after the owner has approved this session.')
        return 2

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    out_dir = args.output or ROOT / 'artifacts/hardware' / f'native-usb-debug-rollback-{stamp}'
    out_dir.mkdir(parents=True, exist_ok=False)

    from tools.setup_usb_debugger import ensure_pmca_on_path
    from tools.usb_backend import register_libusb1_backend
    ensure_pmca_on_path(ROOT)
    usb_backend = register_libusb1_backend()
    from pmca.commands.usb import senserShellCommand

    manifest = {
        'tool': 'tools/rollback_native_usb_debugger.py',
        'tool_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'started': datetime.now(timezone.utc).isoformat(),
        'deploy_receipt': str(args.receipt),
        'deploy_target_id': deploy_manifest.get('target_id'),
        'preload_existed_before_install': preload_existed_before,
        'preload_action': 'delete' if target is None else 'restore_recorded_bytes',
        'camera_writes': f'{PRELOAD_PATH}, {LAUNCHER_PATH}, {DAEMON_PATH} only',
        'usb_backend': usb_backend,
    }

    state: dict[str, object] = {'report': None}

    def on_senser(cam) -> None:
        state['report'] = rollback(cam, previous_preload, preload_existed_before)

    senserShellCommand(driverName='libusb', complete=on_senser)
    manifest['finished'] = datetime.now(timezone.utc).isoformat()
    report = state['report']
    if report is None:
        manifest['state'] = 'senser_session_not_completed'
        (out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        print('Senser session did not complete; the camera state is UNCHANGED or PARTIAL.')
        print('Re-run this tool and check every path before using the camera.')
        print(out_dir)
        return 1

    manifest.update(report)
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    for step in report['steps']:
        print(f"  {step['state']:<18} {step['path']}  ({step.get('action', '')})")
    print(out_dir)
    return 0 if report['state'] == 'completed' else 1


if __name__ == '__main__':
    sys.exit(main())
