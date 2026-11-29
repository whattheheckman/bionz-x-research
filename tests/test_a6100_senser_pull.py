"""Offline tests for the read-only ILCE-6100 Senser pull (no USB, no camera)."""
import hashlib
import shutil
import unittest
from pathlib import Path

from tools.research import a6100_senser_pull as pull

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts/tests/a6100-senser-pull"


class FakeCamera:
    def __init__(self, files=None, errors=None):
        self.files = files or {}
        self.errors = errors or {}
        self.reads = []
        self.writes = []

    def readFile(self, path):  # noqa: N802
        self.reads.append(path)
        if path in self.errors:
            raise Exception(self.errors[path])
        return self.files[path]

    def writeFile(self, path, data):  # noqa: N802
        self.writes.append(path)

    def deleteFile(self, path):  # noqa: N802
        self.writes.append(path)


class TestA6100SenserPull(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(WORK, ignore_errors=True)

    def test_allowlist_is_fixed_and_read_only(self):
        self.assertEqual(len(pull.PULL_PATHS), 5)
        self.assertEqual(pull.PULL_PATHS[0], "/usr/kmod/usb_extcmd.ko")
        self.assertTrue(all(p.startswith(("/usr/lib/", "/usr/kmod/", "/system/")) for p in pull.PULL_PATHS))
        proxy = pull.ReadOnlyCamera(FakeCamera())
        self.assertFalse(hasattr(proxy, "writeFile"))
        self.assertFalse(hasattr(proxy, "deleteFile"))

    def test_pulls_all_files_with_hashes(self):
        files = {p: (p * 3).encode() for p in pull.PULL_PATHS}
        cam = FakeCamera(files)
        report = pull.collect(pull.ReadOnlyCamera(cam), WORK)
        self.assertIsNone(report["stopped_at"])
        self.assertEqual(cam.reads, list(pull.PULL_PATHS))
        self.assertEqual(cam.writes, [])
        for entry in report["results"]:
            data = files[entry["path"]]
            self.assertEqual(entry["state"], "pulled")
            self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual((WORK / entry["file"]).read_bytes(), data)

    def test_absent_path_is_recorded_and_next_path_tried(self):
        first = pull.PULL_PATHS[0]
        files = {p: b"x" for p in pull.PULL_PATHS[1:]}
        cam = FakeCamera(files, {first: "Senser file control error 130"})
        report = pull.collect(cam, WORK)
        self.assertEqual(report["results"][0]["state"], "absent")
        self.assertIsNone(report["stopped_at"])
        self.assertEqual(len(cam.reads), len(pull.PULL_PATHS))

    def test_other_error_stops_without_retry_and_keeps_earlier_files(self):
        second = pull.PULL_PATHS[1]
        files = {pull.PULL_PATHS[0]: b"kept"}
        cam = FakeCamera(files, {second: "Senser file control error 5"})
        report = pull.collect(cam, WORK)
        self.assertEqual(report["stopped_at"], second)
        self.assertEqual(cam.reads, list(pull.PULL_PATHS[:2]))
        self.assertEqual((WORK / report["results"][0]["file"]).read_bytes(), b"kept")

    def test_libusb1_backend_registers(self):
        try:
            import libusb_package  # noqa: F401
        except ImportError:
            self.skipTest("libusb-package not installed")
        self.assertEqual(pull.register_libusb1_backend(), "usb.backend.libusb1")

    def test_refuses_without_confirmation_flag(self):
        self.assertEqual(pull.main([]), 2)
        self.assertEqual(pull.main(["--set", "loader"]), 2)

    def test_loader_set_is_fixed_and_starts_with_the_control_file(self):
        self.assertEqual(pull.PULL_SETS["port"], pull.PULL_PATHS)
        self.assertEqual(pull.LOADER_PATHS,
                         ("/usr/kmod/usb_extcmd.ko", "/usr/lib/libtestcmd.so", "/usr/bin/im.elf"))
        files = {p: p.encode() for p in pull.LOADER_PATHS}
        cam = FakeCamera(files)
        report = pull.collect(pull.ReadOnlyCamera(cam), WORK, pull.LOADER_PATHS)
        self.assertEqual(cam.reads, list(pull.LOADER_PATHS))
        self.assertEqual(cam.writes, [])
        self.assertTrue(all(r["state"] == "pulled" for r in report["results"]))

    def test_jiritsu_set_is_fixed_usr_reads_only(self):
        self.assertEqual(pull.PULL_SETS["jiritsu"], pull.JIRITSU_PATHS)
        self.assertEqual(pull.JIRITSU_PATHS[0], "/usr/kmod/usb_extcmd.ko")
        self.assertTrue(all(p.startswith("/usr/") for p in pull.JIRITSU_PATHS))
        files = {p: p.encode() for p in pull.JIRITSU_PATHS if p != "/usr/lib/libWlanAdjust.so"}
        cam = FakeCamera(files, {"/usr/lib/libWlanAdjust.so": pull.ABSENT_MARKER})
        report = pull.collect(pull.ReadOnlyCamera(cam), WORK, pull.JIRITSU_PATHS)
        self.assertEqual(cam.reads, list(pull.JIRITSU_PATHS))
        self.assertEqual(cam.writes, [])
        self.assertEqual([r["state"] for r in report["results"]], ["pulled", "absent", "pulled", "pulled"])


if __name__ == "__main__":
    unittest.main()
