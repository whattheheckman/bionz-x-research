"""Host test of the a6100 mlv2_guard rect-table selection against both ILCE-6100 FW 1.00 layouts.

Usage (from the repository root, inside WSL / Linux x86_64):
    python3 tools/native_camera/mlv2/test_mlv2_guard_host_a6100.py A6100_BUILD_DIR NEW_OUTPUT_DIR

A6100_BUILD_DIR holds mlv2.req from `build_wsl.sh ... --target a6100`. The guard and the stand-in process are
compiled for the host with -DMLV2_HOST_TEST -DMLV2_TARGET_A6100, so the freeze, PC check, POKETEXT writes,
readback and the rect-table fallback run for real over ptrace. No camera or USB access.

Cases (E9109): the E9101 dump build's layout uses the primary slots; the E9109 build's layout uses the alternate
slots and leaves tab 0's rect (at the primary address) untouched; a layout with neither prefix is refused with
-14 and nothing is written; a second install on the E9109 layout is a no-op.
"""
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
build, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir()
req = (build / "mlv2.req").read_bytes()
h = struct.unpack_from("<9I", req)
shim = req[36 + 12 * h[8]:36 + 12 * h[8] + h[3]]

for src, exe, extra in (("mlv2_guard.c", "guard", ["-DMLV2_HOST_TEST", "-DMLV2_TARGET_A6100"]),
                        ("host_test_target.c", "target", ["-pthread", "-DMLV2_TARGET_A6100"])):
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", *extra, str(HERE / src), "-o", str(out / exe)],
                   check=True)

HEAD = bytes.fromhex("dff800f0")
V2 = (HEAD + struct.pack("<I", h[4]) + bytes.fromhex("00bf00bf00bf00bf"),
      HEAD + struct.pack("<I", h[5]) + bytes.fromhex("00bf00bf00bf4ff0"),
      HEAD + struct.pack("<I", h[6]) + bytes.fromhex("2de9f043"))
RECT = bytes.fromhex("150200005b004200")
ZERO = bytes(8)
TAB0 = bytes.fromhex("110000005b004200")   # first 8 bytes of the 48-byte tab prefix (tab 0's rect)
JUNK = bytes([0x11]) * 8
assert ZERO != RECT


def target(mode):
    d = tempfile.mkdtemp()
    p = subprocess.Popen([str(out / "target"), d, mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    pid = int(p.stdout.readline().split()[1])
    return p, pid


def dump(p):
    p.stdin.write("dump\n"); p.stdin.flush()
    rows = []
    while (line := p.stdout.readline().strip()) != "END":
        rows.append(bytes.fromhex(line.split()[1]))
    return rows  # cave, set_root, refresh, open_item, rect1, rect2, rect1_alt, rect2_alt


def guard(pid, op):
    r = subprocess.run([str(out / "guard"), op, str(build / "mlv2.req")], env={"MLV2_PID": str(pid)},
                       capture_output=True, text=True, timeout=30)
    return r.returncode, r.stdout


log, failures = [], []


def case(name, mode, op, expect_rc, expect_text, check):
    p, pid = target(mode)
    before = dump(p)
    rc, text = guard(pid, op)
    after = dump(p)
    alive = p.poll() is None
    p.stdin.write("quit\n"); p.stdin.flush(); p.wait(5)
    ok = rc == expect_rc and expect_text in text and alive and check(before, after)
    log.append(f"[{'PASS' if ok else 'FAIL'}] {name}: rc={rc}\n" + "".join("    " + l + "\n" for l in text.splitlines()))
    if not ok:
        failures.append(name)


def hooks_and_shim(a):
    return a[0] == shim + bytes(len(a[0]) - len(shim)) and tuple(a[1:4]) == V2


case("E9101 layout: check writes nothing", "a6100_e9101", "check", 0, "STATE hooks=stock", lambda b, a: b == a)
case("E9101 layout: install uses the primary slots", "a6100_e9101", "install", 0, "INSTALLED",
     lambda b, a: hooks_and_shim(a) and a[4] == a[5] == RECT and a[6] == b[6] and a[7] == b[7])
case("E9109 layout: install uses the alternate slots, tab 0 untouched", "a6100_e9109", "install", 0, "INSTALLED",
     lambda b, a: hooks_and_shim(a) and a[6] == a[7] == RECT and a[4] == a[5] == TAB0)
case("neither layout: refused with -14, nothing written", "a6100_none", "install", 1, "MLV2_RESULT=-14",
     lambda b, a: b == a and a[4] == a[5] == a[6] == a[7] == JUNK)

# Idempotence on the E9109 layout: a second install is a no-op and still leaves tab 0 untouched.
p, pid = target("a6100_e9109")
rc1, _ = guard(pid, "install")
mid = dump(p)
rc2, text = guard(pid, "install")
end = dump(p)
p.stdin.write("quit\n"); p.stdin.flush(); p.wait(5)
ok = rc1 == 0 and rc2 == 0 and "ALREADY_INSTALLED" in text and mid == end and end[4] == end[5] == TAB0
log.append(f"[{'PASS' if ok else 'FAIL'}] E9109 layout: second install is a no-op: rc={rc2}\n" +
           "".join("    " + l + "\n" for l in text.splitlines()))
if not ok:
    failures.append("e9109 idempotence")

report = "".join(log) + ("ALL A6100 GUARD CASES PASSED\n" if not failures else f"FAILED: {failures}\n")
(out / "guard-host-test-a6100.txt").write_text(report)
print(report)
sys.exit(1 if failures else 0)
