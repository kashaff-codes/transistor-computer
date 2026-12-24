"""nandscope: build the workbench page from the real project.

Everything shown is produced here from the actual code:
  * the schematic is the netlist gates.ripple_adder() builds
  * the waveforms and power trace are recorded step by step from the simulator
  * the terminal shows the real output of the test suite and of this script
  * the editor shows the real source files

Run with:  python workbench/build.py    then open workbench/index.html
"""

from __future__ import annotations

import io
import json
import keyword
import sys
import time
import tokenize
import unittest
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import gates  # noqa: E402
from transistor import Circuit  # noqa: E402

BITS = 8
log: list[str] = []


def say(line: str = "") -> None:
    print(line)
    log.append(line)


# ----- netlist ---------------------------------------------------------------

def build_adder():
    c = Circuit()
    a = [c.input(f"A{k}") for k in range(BITS)]
    b = [c.input(f"B{k}") for k in range(BITS)]
    cin = c.input("CIN")
    sums, cout = gates.ripple_adder(c, a, b, cin)
    ts = c.transistors
    nands = []
    for i in range(0, len(ts), 4):  # gates.nand adds P(a), P(b), N(a), N(b) in order
        pa, pb = ts[i], ts[i + 1]
        nands.append({"id": i // 4, "ins": [pa.gate, pb.gate], "out": pa.b})
    return c, a, b, sums, cout, nands


def layout(nands, a, b):
    depth = {n: 0 for n in a + b + ["CIN"]}
    for g in nands:
        g["depth"] = depth[g["out"]] = 1 + max(depth[i] for i in g["ins"])
        g["bit"] = g["id"] // 9
    DX, ROW, LANE = 62, 104, 31
    slots: dict = {}
    for g in nands:
        slots.setdefault((g["bit"], g["depth"]), []).append(g)
    for (bit, d), gs in slots.items():
        for k, g in enumerate(gs):
            g["x"] = 80 + d * DX
            g["y"] = 40 + bit * ROW + ROW / 2 + (k - (len(gs) - 1) / 2) * LANE
    pins = {}
    for k in range(BITS):
        pins[f"A{k}"] = [20, 40 + k * ROW + ROW / 2 - 14]
        pins[f"B{k}"] = [20, 40 + k * ROW + ROW / 2 + 14]
    pins["CIN"] = [20, 18]
    width = 80 + (max(depth.values()) + 1) * DX + 60
    height = 40 + BITS * ROW + 20
    return pins, width, height, max(depth.values())


# ----- waveforms -------------------------------------------------------------

def record_waves(c, sums, cout, nands):
    carries = [g["out"] for g in nands if g["id"] % 9 == 8]
    ops = [(0, 0, 0), (255, 1, 0), (170, 85, 0), (127, 1, 0), (200, 100, 0), (15, 240, 1), (99, 28, 0)]
    window = 26
    rows = {"A[7:0]": [], "B[7:0]": [], "CIN": []}
    rows |= {f"C{k + 1}": [] for k in range(BITS)}
    rows |= {"S[7:0]": [], "P(t)": []}

    def bus(names):
        v = 0
        for k, n in enumerate(names):
            bit = c.get(n)
            if bit not in (0, 1):
                return None
            v |= bit << k
        return v

    def sample(power):
        rows["A[7:0]"].append(bus([f"A{k}" for k in range(BITS)]))
        rows["B[7:0]"].append(bus([f"B{k}" for k in range(BITS)]))
        rows["CIN"].append(c.get("CIN"))
        for k, n in enumerate(carries):
            v = c.get(n)
            rows[f"C{k + 1}"].append(v if v in (0, 1) else None)
        rows["S[7:0]"].append(bus(sums))
        rows["P(t)"].append(power)

    c.settle()
    marks = []
    for x, y, ci in ops:
        bits = {f"A{k}": (x >> k) & 1 for k in range(BITS)}
        bits |= {f"B{k}": (y >> k) & 1 for k in range(BITS)}
        c.set(CIN=ci, **bits)
        marks.append({"t": len(rows["P(t)"]), "label": f"{x}+{y}" + (f"+{ci}" if ci else "")})
        sample(0)
        steps = [0]
        c.settle(on_step=lambda ch: (sample(len(ch)), steps.__setitem__(0, steps[0] + 1)))
        got = (bus(sums) or 0) + (c.get(cout) << BITS)
        assert got == x + y + ci
        marks[-1]["steps"] = steps[0]
        for _ in range(window - 1 - steps[0]):
            sample(0)
    return rows, marks


def verify(c, sums, cout):
    ok = 0
    for x in range(1 << BITS):
        for y in range(1 << BITS):
            for ci in (0, 1):
                bits = {f"A{k}": (x >> k) & 1 for k in range(BITS)}
                bits |= {f"B{k}": (y >> k) & 1 for k in range(BITS)}
                c.set(CIN=ci, **bits)
                c.settle()
                got = sum(c.get(s) << k for k, s in enumerate(sums)) + (c.get(cout) << BITS)
                ok += got == x + y + ci
    return ok, 1 << (2 * BITS + 1)


# ----- tests -----------------------------------------------------------------

def run_tests() -> str:
    buf = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py")
    unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
    return buf.getvalue()


# ----- source highlighting ---------------------------------------------------

def highlight(path: Path) -> list[str]:
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    out = [list() for _ in lines]
    marks: dict[int, list] = {}
    prev_name = ""
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        kind, text, (r1, c1), (r2, c2), _ = tok
        cls = None
        if kind == tokenize.COMMENT:
            cls = "cm"
        elif kind == tokenize.STRING:
            cls = "st"
        elif kind == tokenize.NUMBER:
            cls = "nu"
        elif kind == tokenize.NAME:
            if keyword.iskeyword(text) or text in ("self", "None", "True", "False"):
                cls = "kw"
            elif prev_name in ("def", "class"):
                cls = "fn"
            elif text in ("nand", "not_", "and_", "or_", "xor", "mux", "full_adder", "ripple_adder"):
                cls = "fn"
            prev_name = text
        if cls and r1 == r2:
            marks.setdefault(r1, []).append((c1, c2, cls))
        elif cls:
            for r in range(r1, r2 + 1):
                start = c1 if r == r1 else 0
                end = c2 if r == r2 else len(lines[r - 1])
                marks.setdefault(r, []).append((start, end, cls))
    html_lines = []
    for i, line in enumerate(lines, 1):
        pos, parts = 0, []
        for (s, e, cls) in sorted(marks.get(i, [])):
            if s < pos:
                continue
            parts.append(escape(line[pos:s]))
            parts.append(f'<span class="{cls}">{escape(line[s:e])}</span>')
            pos = e
        parts.append(escape(line[pos:]))
        html_lines.append("".join(parts))
    return html_lines


# ----- main ------------------------------------------------------------------

def main():
    t0 = time.perf_counter()
    say("$ python workbench/build.py")
    c, a, b, sums, cout, nands = build_adder()
    say(f"[netlist] ALU_ADD8: {len(c.transistors)} transistors -> {len(nands)} NAND2 cells")
    pins, width, height, depth = layout(nands, a, b)
    say(f"[layout ] depth {depth} · {BITS} bit lanes · canvas {width}x{height}")
    rows, marks = record_waves(c, sums, cout, nands)
    say(f"[trace  ] {len(marks)} ops · {len(rows['P(t)'])} unit-delay steps recorded")
    for m in marks:
        say(f"          {m['label']:>9} settled in {m['steps']:>2} steps")
    v0 = time.perf_counter()
    ok, total = verify(c, sums, cout)
    say(f"[verify ] exhaustive: {ok:,}/{total:,} correct ({time.perf_counter() - v0:.2f}s)")
    if ok != total:
        raise SystemExit("adder is wrong; refusing to build")

    test_out = run_tests().rstrip().splitlines()

    files = {}
    for name in ("gates.py", "transistor.py", "test_gates.py"):
        files[name] = highlight(ROOT / name)
    tree = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".png"))
    say(f"[write  ] workbench/index.html ({time.perf_counter() - t0:.2f}s total)")

    terminal = ["$ python -m unittest -v"] + test_out + [""] + log
    data = {
        "nands": nands, "pins": pins, "width": width, "height": height, "depth": depth,
        "sums": sums, "cout": cout, "carries": [g["out"] for g in nands if g["id"] % 9 == 8],
        "waves": rows, "marks": marks, "files": files, "tree": tree, "terminal": terminal,
        "stats": {"transistors": len(c.transistors), "nands": len(nands),
                  "nets": len({g["out"] for g in nands}) + 2 * BITS + 1,
                  "verified": f"{ok:,}/{total:,}"},
    }
    blob = json.dumps(data).replace("</", "<\\/")
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", blob)
    (HERE / "index.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
