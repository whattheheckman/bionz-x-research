"""Locate the boot-filled rt_t10/rt_t14/rt_t18 tables on another av-cam.bin build (offline, read-only).

The tables live in ``.bss`` and are zero in the file, so their content cannot locate them. Their caller
(ILCE-6400A 1.01: ``0x6379F334``, found with headless Ghidra cross-references; see
``tools/research/ghidra/XrefReport.java``) is position-independent code: it sets a GOT base with
``ldr r5, =lit`` / ``add r5, pc`` and loads each table address with ``ldr r3, =slot_off`` /
``ldr r3, [r5, r3]``. This tool:

1. emulates those PC-relative and GOT loads in the source caller (a self-check: the source tables must
   come out at their known addresses);
2. finds the caller in the target with an instruction pattern in which only ``bl`` displacements and the
   8-bit offsets of ``ldr rX, [pc, #imm]`` are wildcarded, requiring exactly one match;
3. repeats the emulation on the target caller and prints the target table addresses.

Usage: python -m tools.research.open_gate_rt_table_follow --src AVCAM --dst AVCAM [--caller 0x6379F334]
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from capstone.arm import ARM_OP_MEM, ARM_REG_PC

VA = 0x635C6000           # ORIL link base; PA = VA - 0x60000000
LENGTH = 0x90             # caller prologue through the last table store
SOURCE_TABLES = {"rt_t14": 0x64205E4C, "rt_t18": 0x64206734, "rt_t10": 0x64205ABC}  # ILCE-6400A 1.01
RT_T14_STRIDE = 0x78
RT_T14_ROWS = {"PA_RT_T14_M10": 10, "PA_RT_T14_M16": 16, "PA_RT_T14_M17": 17}


def _u32(buf: bytes, va: int) -> int:
    return struct.unpack_from("<I", buf, va - VA)[0]


def emulate_got_loads(buf: bytes, start: int) -> tuple[int | None, list[tuple[int, int, int | None]]]:
    """Return (GOT base, [(instruction VA, slot VA, loaded value)]) for the caller at ``start``."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    md.detail = True
    regs: dict[str, int] = {}
    loads = []
    for ins in md.disasm(buf[start - VA:start - VA + LENGTH], start):
        ops = ins.operands
        if ins.mnemonic.startswith("ldr") and len(ops) == 2 and ops[1].type == ARM_OP_MEM:
            mem, rd = ops[1].mem, ins.reg_name(ops[0].reg)
            if mem.base == ARM_REG_PC:
                regs[rd] = _u32(buf, ((ins.address + 4) & ~3) + mem.disp)
            elif mem.index and ins.reg_name(mem.base) in regs and ins.reg_name(mem.index) in regs:
                slot = (regs[ins.reg_name(mem.base)] + regs[ins.reg_name(mem.index)]) & 0xFFFFFFFF
                value = _u32(buf, slot) if VA <= slot < VA + len(buf) - 4 else None
                loads.append((ins.address, slot, value))
                regs[rd] = value or 0
        elif ins.mnemonic == "add" and len(ops) == 2 and ins.op_str.endswith("pc"):
            rd = ins.reg_name(ops[0].reg)
            if rd in regs:
                regs[rd] = (regs[rd] + ins.address + 4) & 0xFFFFFFFF
    return regs.get("r5"), loads


def code_pattern(buf: bytes, start: int, length: int = LENGTH) -> re.Pattern:
    """Regex of the code with ``bl`` displacements and PC-relative ``ldr`` offsets wildcarded."""
    parts, pos, end = [], start - VA, start - VA + length
    while pos < end:
        h1 = struct.unpack_from("<H", buf, pos)[0]
        if (h1 & 0xF800) == 0xF000 and pos + 4 <= end:
            h2 = struct.unpack_from("<H", buf, pos + 2)[0]
            if (h2 & 0xD000) in (0xD000, 0xC000):
                parts.append(b".{4}")
                pos += 4
                continue
        if (h1 & 0xF800) == 0x4800:
            parts.append(b"." + re.escape(bytes([h1 >> 8])))
            pos += 2
            continue
        if (h1 & 0xE000) == 0xE000 and (h1 & 0x1800):
            parts.append(re.escape(buf[pos:pos + 4]))
            pos += 4
            continue
        parts.append(re.escape(buf[pos:pos + 2]))
        pos += 2
    return re.compile(b"".join(parts), re.S)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src", type=Path, required=True, help="source av-cam.bin (ILCE-6400A 1.01)")
    parser.add_argument("--dst", type=Path, required=True, help="target av-cam.bin")
    parser.add_argument("--caller", type=lambda s: int(s, 16), default=0x6379F334)
    args = parser.parse_args(argv)
    src, dst = args.src.read_bytes(), args.dst.read_bytes()

    _, src_loads = emulate_got_loads(src, args.caller)
    src_values = {v for _, _, v in src_loads}
    missing = [n for n, va in SOURCE_TABLES.items() if va not in src_values]
    if missing:
        print(f"self-check failed: source caller does not load {missing}")
        return 2
    hits = [m.start() + VA for m in code_pattern(src, args.caller).finditer(dst)][:3]
    print(f"target caller matches: {[hex(h) for h in hits]}")
    if len(hits) != 1:
        print("refusing: the target caller is not unique")
        return 2
    _, dst_loads = emulate_got_loads(dst, hits[0])
    if len(dst_loads) != len(src_loads):
        print("refusing: the target caller performs a different number of GOT loads")
        return 2
    found = {}
    for (_, _, sv), (addr, slot, dv) in zip(src_loads, dst_loads):
        for name, va in SOURCE_TABLES.items():
            if sv == va:
                found[name] = dv
                print(f"{name}: source 0x{va:08X} -> target 0x{dv:08X} (shift {dv - va:+#x}; GOT slot 0x{slot:08X},"
                      f" load at 0x{addr:08X})")
    base = found["rt_t14"]
    for name, row in RT_T14_ROWS.items():
        print(f"{name}: PA 0x{base - 0x60000000 + row * RT_T14_STRIDE:08X}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
