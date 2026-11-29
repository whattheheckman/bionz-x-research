"""Unicorn test of the a6100 Mod Loader core's libObj build selection (E9109).

post_menu_key() in an `a6100` core.elf must call operator new, Event::Event and EventManager::push at the
addresses of whichever known ILCE-6100 FW 1.00 libObj.so build is mapped, and call nothing when neither build
matches. libObj images are constructed from the published signatures; the real pulled libObj.so of the E9109
body is used too when it is present locally. Needs a local `build_wsl.sh ... --target a6100` build.
"""
import hashlib
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

try:
    import unicorn as uc
    from unicorn import arm_const as A
    from elftools.elf.elffile import ELFFile
except ImportError:  # pragma: no cover
    uc = None

REF_LIBOBJ_BASE = 0x05D18000
CORE_BASE = 0x40000000
STOP = 0x3F000000
STACK = 0x20000000
MGR_VALUE = 0x12345670
EV_BUF = 0x30000000
KEY_MENU_EVENT = 0x15010102
CTOR_SIG = bytes.fromhex("b50446416000af027243721420")      # from the Thumb entry (odd address)
PUSH_SIG = bytes.fromhex("e9f04184b0044602af08460d")
PLT = struct.pack("<3I", 0xE28FC612, 0xE28CCA6D, 0xE5BCFD14)  # add ip,pc / add ip,ip / ldr pc,[ip]!
BUILDS = {
    "e9101": dict(evmgr=0x1425C70, op_new=0x0FD974, ctor=0x840F7D, push=0x842529),
    "e9109": dict(evmgr=0x1425C60, op_new=0x0FD974, ctor=0x840FED, push=0x842599),
}
E9109_LIBOBJ_SHA256 = "44b48bb148b9f528733b1916ec389e217cfd6987a241aabf1b0e34ddd46e90f2"
LIBOBJ_SPAN = 0x01500000


def _core_elf():
    builds = sorted((ROOT / "artifacts/tests").glob("mlv2-a6100-runtime-select-*/core.elf"))
    return builds[-1] if builds else None


def _constructed(build):
    img = bytearray(LIBOBJ_SPAN)
    b = BUILDS[build]
    img[b["ctor"]:b["ctor"] + len(CTOR_SIG)] = CTOR_SIG
    img[b["push"]:b["push"] + len(PUSH_SIG)] = PUSH_SIG
    img[b["op_new"]:b["op_new"] + 12] = PLT
    struct.pack_into("<I", img, b["evmgr"], MGR_VALUE)
    return bytes(img)


@unittest.skipIf(uc is None, "unicorn/pyelftools not installed")
class TestA6100LibObjSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        elf_path = _core_elf()
        if elf_path is None:
            raise unittest.SkipTest("no local a6100 Mod Loader build (artifacts/tests/mlv2-a6100-runtime-select-*)")
        with elf_path.open("rb") as f:
            elf = ELFFile(f)
            text = elf.get_section_by_name(".text").data()
            syms = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        cls.text = text
        cls.post_menu_key = syms["post_menu_key"]
        cls.libobj_ok = syms["core_libobj_ok"]
        cls.libobj_bias = syms["core_libobj_bias"]

    def _run(self, libobj_image):
        mu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        mu.mem_map(CORE_BASE, (len(self.text) + 0xFFFF) & ~0xFFF)
        mu.mem_write(CORE_BASE, self.text)
        mu.mem_write(CORE_BASE + self.libobj_ok, struct.pack("<I", 1))
        mu.mem_write(CORE_BASE + self.libobj_bias, struct.pack("<I", 0))
        mu.mem_map(REF_LIBOBJ_BASE, LIBOBJ_SPAN)
        mu.mem_write(REF_LIBOBJ_BASE, libobj_image[:LIBOBJ_SPAN])
        mu.mem_map(STACK, 0x20000)
        mu.mem_map(STOP, 0x1000)
        mu.mem_map(EV_BUF, 0x1000)
        calls, svcs = [], []
        stubs = {}
        for b in BUILDS.values():
            stubs[REF_LIBOBJ_BASE + b["op_new"]] = "op_new"
            stubs[(REF_LIBOBJ_BASE + b["ctor"]) & ~1] = "ctor"
            stubs[(REF_LIBOBJ_BASE + b["push"]) & ~1] = "push"

        def on_code(u, address, _size, _data):
            if address in stubs:
                args = [u.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3)]
                calls.append((stubs[address], address, args))
                if stubs[address] == "op_new":
                    u.reg_write(A.UC_ARM_REG_R0, EV_BUF)
                u.reg_write(A.UC_ARM_REG_PC, u.reg_read(A.UC_ARM_REG_LR))

        def on_svc(u, _intno, _data):
            svcs.append(u.reg_read(A.UC_ARM_REG_R7))
            u.reg_write(A.UC_ARM_REG_R0, 0xFFFFFFFF)   # every syscall fails: ml_log writes nothing

        mu.hook_add(uc.UC_HOOK_CODE, on_code)
        mu.hook_add(uc.UC_HOOK_INTR, on_svc)
        mu.reg_write(A.UC_ARM_REG_SP, STACK + 0x10000)
        mu.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        mu.emu_start((CORE_BASE + self.post_menu_key) | 1, STOP, count=200_000)
        return mu.reg_read(A.UC_ARM_REG_R0), calls, svcs

    def _assert_build(self, result, build):
        ret, calls, _ = result
        b = BUILDS[build]
        self.assertEqual(ret, 1)
        self.assertEqual([c[0] for c in calls], ["op_new", "ctor", "push"])
        self.assertEqual(calls[0][1], REF_LIBOBJ_BASE + b["op_new"])
        self.assertEqual(calls[0][2][0], 16)
        self.assertEqual(calls[1][1], (REF_LIBOBJ_BASE + b["ctor"]) & ~1)
        self.assertEqual(calls[1][2], [EV_BUF, KEY_MENU_EVENT, 4, 1])
        self.assertEqual(calls[2][1], (REF_LIBOBJ_BASE + b["push"]) & ~1)
        self.assertEqual(calls[2][2][:3], [MGR_VALUE, EV_BUF, 1])

    def test_e9101_build_calls_its_own_addresses(self):
        self._assert_build(self._run(_constructed("e9101")), "e9101")

    def test_e9109_build_calls_its_own_addresses(self):
        self._assert_build(self._run(_constructed("e9109")), "e9109")

    def test_neither_build_calls_nothing(self):
        img = bytearray(LIBOBJ_SPAN)
        for b in BUILDS.values():                   # manager pointers present, no matching code
            struct.pack_into("<I", img, b["evmgr"], MGR_VALUE)
        ret, calls, svcs = self._run(bytes(img))
        self.assertEqual(ret, 0)
        self.assertEqual(calls, [])
        self.assertTrue(svcs, "expected the refusal to be logged")

    def test_e9101_code_with_one_byte_changed_is_refused(self):
        img = bytearray(_constructed("e9101"))
        img[BUILDS["e9101"]["push"] + 5] ^= 0xFF
        ret, calls, _ = self._run(bytes(img))
        self.assertEqual((ret, calls), (0, []))

    def test_real_e9109_libobj_selects_e9109(self):
        pulls = sorted((ROOT / "artifacts/hardware").glob("ilce-6100-1.00-port-pull-*/usr__lib__libObj.so"))
        real = next((p for p in pulls if hashlib.sha256(p.read_bytes()).hexdigest() == E9109_LIBOBJ_SHA256), None)
        if real is None:
            self.skipTest("E9109 libObj.so pull not present locally")
        img = bytearray(LIBOBJ_SPAN)
        data = real.read_bytes()
        img[:len(data)] = data
        struct.pack_into("<I", img, BUILDS["e9109"]["evmgr"], MGR_VALUE)   # .bss: set by firmware at run time
        self._assert_build(self._run(bytes(img)), "e9109")


if __name__ == "__main__":
    unittest.main()
