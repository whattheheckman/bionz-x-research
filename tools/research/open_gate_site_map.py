"""Map Open Gate sites from the ILCE-6400A 1.01 build onto another body's files (offline, fail-closed).

The source addresses are parsed from the ``TARGET_ILCE6400A`` blocks of ``mods/open_gate/open_gate.c`` so the
map cannot drift from the mod. For every site the stock bytes around it in the source file are searched in the
target file; the window grows until it matches exactly once. A site is reported ``UNIQUE`` with its target
address only when the match is unique; otherwise ``AMBIGUOUS`` or ``ABSENT``. Nothing is guessed, and no
constant offset is assumed between builds.

Tables that embed link-time pointers (for example the IMX284 register list, whose rows start with a pointer
to a register descriptor) can never match exactly across builds. When no exact window matches at all, a
second pass wildcards every 4-byte-aligned word whose value lies in the image's own address range and again
requires a unique match (``method: pointer_masked``). If the site's own bytes fall in a wildcarded word the
state is ``UNIQUE_SITE_MASKED``: located, but its stock bytes are not checked and need manual review.

av-cam.bin sites are physical addresses of the ORIL image (PA = file offset + 0x035C6000); libmpr.so sites are
file offsets. Inputs are read only; the report goes to a new directory.

Usage:
  python -m tools.research.open_gate_site_map --src-avcam A --src-libmpr B \
      --target NAME:AVCAM:LIBMPR [--target ...] --out NEW_DIR
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "mods/open_gate/open_gate.c"
AVCAM_PHYS_BASE = 0x035C6000
AVCAM_LINK_VA = 0x635C6000
WINDOWS = (16, 24, 32, 48, 64, 96, 128, 192, 256)

_DEFINE = re.compile(r"^#define\s+((?:PA|MPR_ENCOPEN)_\w+)\s+0x([0-9A-Fa-f]+)u", re.M)
_ARRAY = re.compile(r"static const uint32_t (\w+)\[\d+\] = \{([^}]*)\};", re.S)


def _ilce6400a_blocks(text: str) -> list[str]:
    """Return the source text of every ILCE-6400A block, up to its ``#else``.

    Accepts ``#ifdef TARGET_ILCE6400A`` and the ``#elif defined(TARGET_ILCE6400A)`` form used once other
    targets precede it.
    """
    blocks = []
    pattern = r"(?:#ifdef TARGET_ILCE6400A|#elif defined\(TARGET_ILCE6400A\))\n(.*?)\n#else"
    for match in re.finditer(pattern, text, re.S):
        blocks.append(match.group(1))
    return blocks


def parse_sites(text: str) -> list[dict]:
    """Extract the ILCE-6400A site list: name, kind (avcam/libmpr) and source address."""
    sites = []
    for block in _ilce6400a_blocks(text):
        for name, value in _DEFINE.findall(block):
            kind = "libmpr" if name.startswith("MPR_") else "avcam"
            sites.append({"name": name, "kind": kind, "src": int(value, 16)})
        for array, body in _ARRAY.findall(block):
            kind = "libmpr" if array.startswith("MPR_") else "avcam"
            for i, value in enumerate(re.findall(r"0x([0-9A-Fa-f]+)u", body)):
                sites.append({"name": f"{array}[{i}]", "kind": kind, "src": int(value, 16)})
    return sites


def _offset(site: dict) -> int:
    return site["src"] - AVCAM_PHYS_BASE if site["kind"] == "avcam" else site["src"]


def _address(kind: str, offset: int) -> int:
    return offset + AVCAM_PHYS_BASE if kind == "avcam" else offset


def _find_all(hay: bytes, needle: bytes, limit: int = 3) -> list[int]:
    hits, start = [], 0
    while len(hits) < limit:
        pos = hay.find(needle, start)
        if pos < 0:
            break
        hits.append(pos)
        start = pos + 1
    return hits


def _window(src: bytes, offset: int, width: int) -> tuple[int, int]:
    lo = max(0, offset - width // 2)
    lo -= lo % 2  # keep Thumb halfword alignment of the window start
    return lo, min(len(src), lo + width)


def pointer_range(kind: str, size: int) -> tuple[int, int]:
    """Values treated as link-time pointers for the masked search.

    av-cam.bin: virtual addresses of the ORIL image (linked at 0x635C6000) plus 4 MiB for .bss.
    libmpr.so: in-object addresses (linked at 0) from 0x1000 to the file size plus 1 MiB.
    """
    if kind == "avcam":
        return AVCAM_LINK_VA, AVCAM_LINK_VA + size + 0x400000
    return 0x1000, size + 0x100000


def _masked_pattern(src: bytes, lo: int, hi: int, offset: int, ptr_range: tuple[int, int]):
    """Regex for ``src[lo:hi]`` with every aligned pointer-like word wildcarded.

    Returns ``(pattern, masked_words, site_masked)``; ``site_masked`` is True when the 4 bytes at
    ``offset`` fall inside a wildcarded word, so the site's own stock bytes would go unchecked.
    """
    lo_ptr, hi_ptr = ptr_range
    parts, masked, site_masked, pos = [], 0, False, lo
    while pos < hi:
        if pos % 4 == 0 and pos + 4 <= hi:
            value = struct.unpack_from("<I", src, pos)[0]
            if lo_ptr <= value < hi_ptr:
                parts.append(b".{4}")
                masked += 1
                if pos < offset + 2 and offset < pos + 4:
                    site_masked = True
                pos += 4
                continue
        parts.append(re.escape(src[pos:pos + 1]))
        pos += 1
    return re.compile(b"".join(parts), re.S), masked, site_masked


def _masked_search(src: bytes, dst: bytes, offset: int, ptr_range: tuple[int, int]) -> dict | None:
    """Pointer-masked fallback; returns a result only when some window has masked words."""
    last = None
    for width in WINDOWS:
        lo, hi = _window(src, offset, width)
        # Whole words only: a window that starts or ends inside a pointer would keep part of it unmasked.
        lo -= lo % 4
        hi = min(len(src), hi + (-hi % 4))
        rx, masked, site_masked = _masked_pattern(src, lo, hi, offset, ptr_range)
        if not masked:
            continue  # nothing to mask: identical to the exact search that already failed
        hits = []
        for match in rx.finditer(dst):
            hits.append(match.start())
            if len(hits) > 2:
                break
        base = {"method": "pointer_masked", "window": hi - lo, "masked_words": masked}
        if len(hits) == 1:
            state = "UNIQUE_SITE_MASKED" if site_masked else "UNIQUE"
            return {**base, "state": state, "target_offset": hits[0] + (offset - lo)}
        last = {**base, "state": "AMBIGUOUS" if hits else "ABSENT", "hits": len(hits)}
        if not hits:
            break
    return last


def map_site(src: bytes, dst: bytes, offset: int, ptr_range: tuple[int, int] | None = None) -> dict:
    """Locate the source window around ``offset`` in ``dst``; grow it until the match is unique.

    The exact search runs first. Only when no exact window matches at all and ``ptr_range`` is given,
    a pointer-masked search runs (see ``_masked_pattern``). Ambiguous exact results are not loosened.
    """
    if not 0 <= offset < len(src):
        return {"state": "OUT_OF_SOURCE"}
    last = None
    for width in WINDOWS:
        lo, hi = _window(src, offset, width)
        hits = _find_all(dst, src[lo:hi])
        if len(hits) == 1:
            return {"state": "UNIQUE", "method": "exact", "target_offset": hits[0] + (offset - lo),
                    "window": hi - lo}
        last = {"state": "AMBIGUOUS" if hits else "ABSENT", "method": "exact", "window": hi - lo,
                "hits": len(hits)}
        if not hits:
            break  # wider windows cannot match if this one does not
    if last["state"] == "ABSENT" and ptr_range is not None:
        masked = _masked_search(src, dst, offset, ptr_range)
        if masked is not None:
            return masked
    return last


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(src_avcam: Path, src_libmpr: Path, targets: list[tuple[str, Path, Path]]) -> dict:
    sources = {"avcam": src_avcam.read_bytes(), "libmpr": src_libmpr.read_bytes()}
    sites = parse_sites(SOURCE.read_text(encoding="utf-8"))
    report = {
        "tool": "tools/research/open_gate_site_map.py",
        "mod_source": {"path": "mods/open_gate/open_gate.c", "sha256": _sha(SOURCE.read_bytes())},
        "source": {k: {"path": str(p), "bytes": len(sources[k]), "sha256": _sha(sources[k])}
                   for k, p in (("avcam", src_avcam), ("libmpr", src_libmpr))},
        "targets": {},
        "sites": [],
    }
    loaded = {}
    for name, avcam, libmpr in targets:
        data = {"avcam": avcam.read_bytes(), "libmpr": libmpr.read_bytes()}
        loaded[name] = data
        report["targets"][name] = {k: {"path": str(p), "bytes": len(data[k]), "sha256": _sha(data[k])}
                                   for k, p in (("avcam", avcam), ("libmpr", libmpr))}
    for site in sites:
        off = _offset(site)
        row = {"name": site["name"], "kind": site["kind"], "src": f"0x{site['src']:08X}"}
        src_bytes = sources[site["kind"]]
        ptr_range = pointer_range(site["kind"], len(src_bytes))
        for name, data in loaded.items():
            result = map_site(src_bytes, data[site["kind"]], off, ptr_range)
            if "target_offset" in result:
                addr = _address(site["kind"], result["target_offset"])
                result["target"] = f"0x{addr:08X}"
                result["delta"] = addr - site["src"]
            row[name] = result
        report["sites"].append(row)
    summary = {}
    for name in loaded:
        states = [row[name]["state"] for row in report["sites"]]
        summary[name] = {s: states.count(s) for s in sorted(set(states))}
    report["summary"] = summary
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--src-avcam", type=Path, required=True)
    parser.add_argument("--src-libmpr", type=Path, required=True)
    parser.add_argument("--target", action="append", required=True,
                        help="NAME:AVCAM_PATH:LIBMPR_PATH (repeatable)")
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    args = parser.parse_args(argv)
    targets = []
    for spec in args.target:
        name, avcam, libmpr = spec.split("|") if "|" in spec else spec.split(":", 2)
        targets.append((name, Path(avcam), Path(libmpr)))
    report = run(args.src_avcam, args.src_libmpr, targets)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "site_map.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    print(args.out / "site_map.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
