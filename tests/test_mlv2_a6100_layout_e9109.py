"""The second known ILCE-6100 FW 1.00 build (E9109) in the Mod Loader v2 a6100 layout module.

Uses the E9109 body's pulled files when present locally (git-ignored); skips otherwise.
"""
import unittest
from pathlib import Path

from tools.native_camera.mlv2 import a6100_layout as layout

ROOT = Path(__file__).resolve().parents[1]


def _pulled(name):
    for pattern in ("ilce-6100-1.00-port-pull-*", "ilce-6100-1.00-loader-pull-*"):
        for d in sorted((ROOT / "artifacts/hardware").glob(pattern)):
            if (d / name).is_file():
                return (d / name).read_bytes()
    return None


class TestE9109Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vu2 = _pulled("usr__lib__viewUnified2.so")
        cls.obj = _pulled("usr__lib__libObj.so")
        cls.testcmd = _pulled("usr__lib__libtestcmd.so")
        if cls.vu2 is None:
            raise unittest.SkipTest("E9109 viewUnified2.so pull not present locally")

    def test_identify(self):
        self.assertEqual(layout.identify(self.vu2), "e9109")
        with self.assertRaises(layout.LayoutMismatch):
            layout.identify(self.vu2[:-1] + bytes([self.vu2[-1] ^ 0xFF]))

    def test_e9101_verifier_refuses_the_e9109_build(self):
        with self.assertRaises(layout.LayoutMismatch):
            layout.verify(self.vu2)
        with self.assertRaises(layout.LayoutMismatch):
            layout.verify(self.vu2, expect_sha256=None)   # rect prefix is not at the E9101 positions

    def test_e9109_view_items(self):
        out = layout.verify_e9109(self.vu2)
        self.assertEqual(out["set_root"]["offset"], 0x5acc0c)
        self.assertEqual(out["SET_TEXT"]["offset"], 0x150030)
        self.assertEqual(out["rect_tbl1_slot6"]["offset"], 0x8039b4)
        self.assertEqual(out["rect_tbl2_slot6"]["offset"], 0x803a34)
        self.assertEqual(out["v1_anchor"]["offset"], 0xb7a658)

    def test_e9109_libobj_items(self):
        if self.obj is None:
            self.skipTest("E9109 libObj.so pull not present")
        out = layout.verify_libobj_e9109(self.obj)
        self.assertEqual(out["event_ctor"]["offset"], 0x840fed)
        self.assertEqual(out["event_push"]["offset"], 0x842599)
        self.assertEqual(out["event_mgr"]["offset"], 0x1425c60)
        with self.assertRaises(layout.LayoutMismatch):
            layout.verify_libobj(self.obj)                 # the E9101-build verifier must refuse it

    def test_e9109_cave(self):
        if self.testcmd is None:
            self.skipTest("E9109 libtestcmd.so pull not present")
        cave = layout.verify_cave_e9109(self.testcmd)
        self.assertEqual((cave["start"], cave["size"], cave["page_end"]), (0x2800, 2048, 0x3000))
        with self.assertRaises(layout.LayoutMismatch):
            layout.verify_cave(self.testcmd)               # the E9101-build cave check pins the other file

    def test_c_sources_carry_the_same_e9109_values(self):
        guard = (ROOT / "tools/native_camera/mlv2/mlv2_guard.c").read_text(encoding="utf-8")
        core = (ROOT / "tools/native_camera/mlv2/core.c").read_text(encoding="utf-8")
        self.assertIn("RECT_TBL1_SLOT6_FW200 (REF_VIEW_BASE + 0x8039b4u)", guard)
        self.assertIn("RECT_TBL2_SLOT6_FW200 (REF_VIEW_BASE + 0x803a34u)", guard)
        for value in ("0x1425c60u", "0x00840fedu", "0x00842599u"):
            self.assertIn(value, core)


if __name__ == "__main__":
    unittest.main()
