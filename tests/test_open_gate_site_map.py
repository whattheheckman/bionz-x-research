"""Offline tests for the fail-closed Open Gate site mapper (constructed bytes only)."""
import unittest

from tools.research import open_gate_site_map as sm


class TestOpenGateSiteMap(unittest.TestCase):
    def test_parses_only_the_ilce6400a_blocks(self):
        text = sm.SOURCE.read_text(encoding="utf-8")
        sites = sm.parse_sites(text)
        names = {s["name"] for s in sites}
        self.assertIn("PA_SEL24_4K", names)
        self.assertIn("MPR_ENCOPEN_4K_OFF", names)
        self.assertIn("VENC_HD_PAS[27]", names)
        by_name = {s["name"]: s for s in sites}
        self.assertEqual(by_name["PA_SEL24_4K"]["src"], 0x0390C184)  # 6400A value, not the 6400 2.00 one
        self.assertEqual(by_name["MPR_4K_U32_OFFS[0]"]["kind"], "libmpr")
        self.assertEqual(len([s for s in sites if s["name"].startswith("VENC_")]), 42)

    def test_unique_match_with_shift(self):
        src = bytes(range(256)) * 2
        site = 300
        dst = b"\xAA" * 100 + src[site - 64:site + 64] + b"\xBB" * 100
        result = sm.map_site(src, dst, site)
        self.assertEqual(result["state"], "UNIQUE")
        self.assertEqual(result["target_offset"], 100 + 64)

    def test_repeated_content_is_ambiguous_not_guessed(self):
        src = b"\x00" * 64 + b"\x11\x22\x33\x44" * 128
        dst = src + src
        result = sm.map_site(src, dst, 128)
        self.assertEqual(result["state"], "AMBIGUOUS")
        self.assertNotIn("target_offset", result)

    def test_missing_content_is_absent(self):
        src = bytes(range(256))
        result = sm.map_site(src, b"\xFF" * 1024, 100)
        self.assertEqual(result["state"], "ABSENT")


if __name__ == "__main__":
    unittest.main()
