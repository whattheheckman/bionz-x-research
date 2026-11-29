"""Offline tests for the fail-closed Open Gate site mapper (constructed bytes only)."""
import struct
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

    def _rows(self, pointer_base, count=8):
        rows = b""
        for i in range(count):
            rows += struct.pack("<I", pointer_base + i * 0x14) + bytes([i, 0x41, 0x40, i ^ 0x5A]) * 4
        return rows

    def test_pointer_masked_match_when_pointers_moved(self):
        pr = sm.pointer_range("avcam", 0x1000000)
        src = b"\x00" * 64 + self._rows(0x645A6B40) + b"\x00" * 64
        dst = b"\xEE" * 200 + self._rows(0x64582A48) + b"\xEE" * 200
        site = 64 + 0x14 * 3 + 6  # a value byte inside row 3
        exact = sm.map_site(src, dst, site)
        self.assertEqual(exact["state"], "ABSENT")
        result = sm.map_site(src, dst, site, pr)
        self.assertEqual(result["state"], "UNIQUE")
        self.assertEqual(result["method"], "pointer_masked")
        self.assertEqual(result["target_offset"], 200 + 0x14 * 3 + 6)
        self.assertGreater(result["masked_words"], 0)

    def test_masked_window_never_splits_a_pointer(self):
        # A site 14 bytes into a 20-byte row: a halfword-aligned window would start inside the
        # row's pointer word and keep two pointer bytes unmasked (the reglist case).
        pr = sm.pointer_range("avcam", 0x1000000)
        src = b"\x00" * 64 + self._rows(0x645A6B40) + b"\x00" * 64
        dst = b"\xEE" * 200 + self._rows(0x64582A48) + b"\xEE" * 200
        site = 64 + 0x14 * 4 + 14
        result = sm.map_site(src, dst, site, pr)
        self.assertEqual(result["state"], "UNIQUE")
        self.assertEqual(result["target_offset"], 200 + 0x14 * 4 + 14)

    def test_site_inside_a_masked_word_is_flagged(self):
        pr = sm.pointer_range("avcam", 0x1000000)
        src = b"\x00" * 64 + self._rows(0x645A6B40) + b"\x00" * 64
        dst = b"\xEE" * 200 + self._rows(0x64582A48) + b"\xEE" * 200
        site = 64 + 0x14 * 3  # the pointer word of row 3
        result = sm.map_site(src, dst, site, pr)
        self.assertEqual(result["state"], "UNIQUE_SITE_MASKED")

    def test_ambiguous_exact_is_not_loosened(self):
        pr = sm.pointer_range("avcam", 0x1000000)
        src = b"\x00" * 64 + b"\x11\x22\x33\x44" * 128
        result = sm.map_site(src, src + src, 128, pr)
        self.assertEqual(result["state"], "AMBIGUOUS")
        self.assertEqual(result["method"], "exact")

    def test_missing_content_is_absent(self):
        src = bytes(range(256))
        result = sm.map_site(src, b"\xFF" * 1024, 100)
        self.assertEqual(result["state"], "ABSENT")


if __name__ == "__main__":
    unittest.main()
