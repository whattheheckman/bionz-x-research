"""Tests for the native USB debugger rollback (offline, with a fake Senser camera).

No hardware and no USB are involved: ``FakeSenserCamera`` emulates FileControl READ/WRITE/DELETE
semantics, including Senser error 130 for an absent path.
"""
import json
from pathlib import Path
import tempfile
import unittest

from tools.rollback_native_usb_debugger import (
    DAEMON_PATH,
    LAUNCHER_PATH,
    PRELOAD_PATH,
    desired_preload,
    load_receipt,
    rollback,
)

LAUNCHER_LINE = b'/setting/usb_debug_launcher.so'


class FakeSenserCamera:
    """Minimal FileControl stand-in: READ, WRITE and DELETE over an in-memory filesystem."""

    def __init__(self, files: dict[str, bytes], *, undeletable: set[str] | None = None):
        self.files = dict(files)
        self.undeletable = undeletable or set()
        self.log: list[tuple[str, str]] = []

    def readFile(self, path):  # noqa: N802 (PMCA naming)
        self.log.append(('read', path))
        if path not in self.files:
            raise Exception(f'Senser file control error 130 ({path})')
        return self.files[path]

    def writeFile(self, path, data):  # noqa: N802
        self.log.append(('write', path))
        self.files[path] = bytes(data)

    def deleteFile(self, path):  # noqa: N802
        self.log.append(('delete', path))
        if path in self.undeletable:
            return  # silently ignored, as a read-only mount would
        self.files.pop(path, None)


def _installed(preload: bytes) -> dict[str, bytes]:
    return {
        PRELOAD_PATH: preload,
        LAUNCHER_PATH: b'LAUNCHER-PAYLOAD',
        DAEMON_PATH: b'DAEMON-PAYLOAD',
    }


class TestDesiredPreload(unittest.TestCase):
    def test_deletes_when_file_did_not_exist_before_install(self):
        self.assertIsNone(desired_preload(b'', preload_existed_before=False))

    def test_strips_only_the_launcher_line_when_file_existed(self):
        previous = b'/usr/lib/libsomething.so\n'
        self.assertEqual(
            desired_preload(previous, preload_existed_before=True),
            b'/usr/lib/libsomething.so\n',
        )

    def test_removes_launcher_line_if_recorded_bytes_already_contained_it(self):
        previous = b'/usr/lib/libsomething.so\n' + LAUNCHER_LINE + b'\n'
        restored = desired_preload(previous, preload_existed_before=True)
        self.assertNotIn(LAUNCHER_LINE, restored.split(b'\n'))
        self.assertIn(b'/usr/lib/libsomething.so', restored.split(b'\n'))


class TestRollback(unittest.TestCase):
    def test_a6100_case_deletes_all_three_paths_and_verifies(self):
        """A6100: preload_existed_before is False, so the preload file is deleted, not rewritten."""
        cam = FakeSenserCamera(_installed(LAUNCHER_LINE + b'\n'))
        report = rollback(cam, previous_preload=b'', preload_existed_before=False)

        self.assertEqual(report['state'], 'completed')
        self.assertIsNone(report['stopped_at'])
        self.assertEqual([s['state'] for s in report['steps']], ['removed'] * 3)
        self.assertEqual(cam.files, {})

    def test_preload_is_cleared_before_the_launcher_library_is_deleted(self):
        cam = FakeSenserCamera(_installed(LAUNCHER_LINE + b'\n'))
        rollback(cam, previous_preload=b'', preload_existed_before=False)

        mutations = [(op, path) for op, path in cam.log if op in ('write', 'delete')]
        self.assertEqual(mutations[0], ('delete', PRELOAD_PATH))
        self.assertLess(
            mutations.index(('delete', PRELOAD_PATH)),
            mutations.index(('delete', LAUNCHER_PATH)),
        )

    def test_restores_recorded_bytes_when_preload_existed_before(self):
        previous = b'/usr/lib/libpre.so\n'
        cam = FakeSenserCamera(_installed(previous.rstrip() + b'\n' + LAUNCHER_LINE + b'\n'))
        report = rollback(cam, previous_preload=previous, preload_existed_before=True)

        self.assertEqual(report['state'], 'completed')
        self.assertEqual(report['steps'][0]['state'], 'restored')
        self.assertNotIn(LAUNCHER_LINE, cam.files[PRELOAD_PATH].split(b'\n'))
        self.assertIn(b'/usr/lib/libpre.so', cam.files[PRELOAD_PATH].split(b'\n'))
        self.assertNotIn(LAUNCHER_PATH, cam.files)
        self.assertNotIn(DAEMON_PATH, cam.files)

    def test_is_idempotent_on_an_already_clean_camera(self):
        cam = FakeSenserCamera({})
        report = rollback(cam, previous_preload=b'', preload_existed_before=False)

        self.assertEqual(report['state'], 'completed')
        self.assertEqual([s['state'] for s in report['steps']], ['already_absent'] * 3)

    def test_reports_partial_install_without_failing(self):
        """Launcher present but daemon never uploaded: clean up what exists, report the rest."""
        cam = FakeSenserCamera({LAUNCHER_PATH: b'LAUNCHER-PAYLOAD'})
        report = rollback(cam, previous_preload=b'', preload_existed_before=False)

        self.assertEqual(report['state'], 'completed')
        states = {s['path']: s['state'] for s in report['steps']}
        self.assertEqual(states[PRELOAD_PATH], 'already_absent')
        self.assertEqual(states[LAUNCHER_PATH], 'removed')
        self.assertEqual(states[DAEMON_PATH], 'already_absent')

    def test_stops_and_reports_when_a_delete_does_not_take_effect(self):
        """A silently-ignored delete must not be reported as a successful rollback."""
        cam = FakeSenserCamera(_installed(LAUNCHER_LINE + b'\n'),
                               undeletable={LAUNCHER_PATH})
        report = rollback(cam, previous_preload=b'', preload_existed_before=False)

        self.assertEqual(report['state'], 'stopped_on_verification_failure')
        self.assertEqual(report['stopped_at'], LAUNCHER_PATH)
        self.assertEqual(report['steps'][-1]['state'], 'verification_failed')
        # It stopped before touching the daemon.
        self.assertIn(DAEMON_PATH, cam.files)

    def test_stops_when_the_preload_cannot_be_removed(self):
        cam = FakeSenserCamera(_installed(LAUNCHER_LINE + b'\n'),
                               undeletable={PRELOAD_PATH})
        report = rollback(cam, previous_preload=b'', preload_existed_before=False)

        self.assertEqual(report['state'], 'stopped_on_verification_failure')
        self.assertEqual(report['stopped_at'], PRELOAD_PATH)
        # The payloads are left in place, so the preload never names a missing object.
        self.assertIn(LAUNCHER_PATH, cam.files)
        self.assertIn(DAEMON_PATH, cam.files)


class TestLoadReceipt(unittest.TestCase):
    def _receipt(self, tmp: Path, manifest: dict, before: bytes = b'') -> Path:
        tmp.mkdir(parents=True, exist_ok=True)
        (tmp / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        (tmp / 'ld.so.preload.before').write_bytes(before)
        return tmp

    def test_reads_preload_state_from_the_deploy_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            receipt = self._receipt(
                Path(td) / 'r',
                {'target_id': 'ilce_6100', 'preload_existed_before': False},
            )
            previous, existed, manifest = load_receipt(receipt)
            self.assertEqual(previous, b'')
            self.assertFalse(existed)
            self.assertEqual(manifest['target_id'], 'ilce_6100')

    def test_refuses_a_manifest_without_the_recorded_preload_state(self):
        with tempfile.TemporaryDirectory() as td:
            receipt = self._receipt(Path(td) / 'r', {'target_id': 'ilce_6100'})
            with self.assertRaises(KeyError):
                load_receipt(receipt)

    def test_refuses_a_receipt_directory_missing_its_files(self):
        with tempfile.TemporaryDirectory() as td:
            empty = Path(td) / 'empty'
            empty.mkdir()
            with self.assertRaises(FileNotFoundError):
                load_receipt(empty)


if __name__ == '__main__':
    unittest.main()
