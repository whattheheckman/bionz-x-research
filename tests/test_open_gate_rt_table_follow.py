"""Offline tests for the rt-table follower's instruction pattern (constructed Thumb bytes only)."""
import struct
import unittest

from tools.research import open_gate_rt_table_follow as rf


def _code(bl_disp_hi, lit_imm, opcode=0x4620):
    # push {r4,lr}; ldr r5,[pc,#lit]; bl <disp>; mov r0,r4 (or a changed opcode); pop {r4,pc}
    return struct.pack("<HHHHHH", 0xB510, 0x4D00 | lit_imm, 0xF000 | bl_disp_hi, 0xF800, opcode, 0xBD10)


class TestRtTableFollow(unittest.TestCase):
    def _image(self, code, pad=64):
        return b"\x00" * pad + code + b"\x00" * pad

    def test_pattern_ignores_bl_displacement_and_pc_literal_offset(self):
        src = self._image(_code(0x012, 0x05))
        dst = self._image(_code(0x3A7, 0x11), pad=128)
        pat = rf.code_pattern(src, rf.VA + 64, 12)
        hits = [m.start() for m in pat.finditer(dst)]
        self.assertEqual(hits, [128])

    def test_pattern_rejects_a_changed_opcode(self):
        src = self._image(_code(0x012, 0x05))
        dst = self._image(_code(0x012, 0x05, opcode=0x4628))  # mov r0,r5 instead of mov r0,r4
        pat = rf.code_pattern(src, rf.VA + 64, 12)
        self.assertEqual(list(pat.finditer(dst)), [])

    def test_ldr_destination_register_is_kept(self):
        src = self._image(_code(0x012, 0x05))
        dst = bytearray(src)
        struct.pack_into("<H", dst, 64 + 2, 0x4C05)  # ldr r4 instead of ldr r5
        pat = rf.code_pattern(src, rf.VA + 64, 12)
        self.assertEqual(list(pat.finditer(bytes(dst))), [])


if __name__ == "__main__":
    unittest.main()
