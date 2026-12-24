"""Render the REAL 8-bit adder netlist as a blueprint-style schematic, story-sized.

Nothing here is decorative fake wiring: the gates and every wire come from the
transistors gates.ripple_adder() actually builds.

Run with:  python diagrams/story.py      -> diagrams/story.png (1080x1920)
"""

from __future__ import annotations

import sys
from pathlib import Path
from zlib import crc32

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import gates  # noqa: E402
from transistor import Circuit  # noqa: E402

W, H, S = 1080, 1920, 2  # final size, supersampling factor
BITS = 8

BG = (6, 14, 26)
GRID = (13, 30, 52)
GRID_MAJOR = (20, 44, 76)
WIRE = (86, 170, 255)
WIRE_DIM = (52, 104, 168)
CARRY = (255, 72, 160)
GATE = (255, 184, 76)
INK = (214, 228, 245)
DIM = (110, 135, 165)

MONO = "C:/Windows/Fonts/consola.ttf"
MONO_B = "C:/Windows/Fonts/consolab.ttf"


def font(size, bold=False):
    return ImageFont.truetype(MONO_B if bold else MONO, int(size * S))


def p(x, y):
    return (x * S, y * S)


# ----- netlist ---------------------------------------------------------------

def netlist():
    c = Circuit()
    a = [c.input(f"A{k}") for k in range(BITS)]
    b = [c.input(f"B{k}") for k in range(BITS)]
    cin = c.input("CIN")
    sums, cout = gates.ripple_adder(c, a, b, cin)
    ts = c.transistors
    assert len(ts) % 4 == 0
    nands = []
    for i in range(0, len(ts), 4):  # gates.nand adds P(a), P(b), N(a), N(b) in order
        pa, pb, _, _ = ts[i:i + 4]
        nands.append({"ins": (pa.gate, pb.gate), "out": pa.b, "id": i // 4})
    return c, a, b, cin, sums, cout, nands


def verify(c, sums, cout):
    """Check this exact adder on every input: 256 x 256 x carry-in."""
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


def layout(nands, a, b):
    driver = {g["out"]: g for g in nands}
    depth = {n: 0 for n in a + b + ["CIN"]}
    for g in nands:  # gates are created in dependency order
        g["depth"] = depth[g["out"]] = 1 + max(depth[i] for i in g["ins"])
        g["bit"] = g["id"] // 9
    max_depth = max(g["depth"] for g in nands)

    top, bottom = 300, 1530
    row = (bottom - top) / max_depth
    left, right = 60, W - 60
    col = (right - left) / BITS

    slots = {}
    for g in nands:
        slots.setdefault((g["bit"], g["depth"]), []).append(g)
    for (bit, d), gs in slots.items():
        for k, g in enumerate(gs):
            spread = 46
            g["x"] = left + col * (bit + 0.5) + (k - (len(gs) - 1) / 2) * spread
            g["y"] = top + row * (d - 0.5)
    pins = {}
    for k in range(BITS):
        cx = left + col * (k + 0.5)
        pins[f"A{k}"] = (cx - 22, top - 70)
        pins[f"B{k}"] = (cx + 22, top - 70)
    pins["CIN"] = (left - 20, top - 70)
    return driver, pins, row, max_depth


# ----- drawing ---------------------------------------------------------------

GW, GH = 30, 34  # gate size


def gate_pins(g):
    x, y = g["x"], g["y"]
    return [(x - GW / 4, y - GH / 2), (x + GW / 4, y - GH / 2)], (x, y + GH / 2 + 10)


def draw_gate(d, g):
    x, y = g["x"], g["y"]
    r = GW / 2
    body_top, body_mid = y - GH / 2, y + GH / 2 - r
    pts = [p(x - r, body_mid), p(x - r, body_top), p(x + r, body_top), p(x + r, body_mid)]
    d.line(pts, fill=GATE, width=int(2.2 * S), joint="curve")
    d.arc([p(x - r, body_mid - r), p(x + r, body_mid + r)], 0, 180, fill=GATE, width=int(2.2 * S))
    br = 4
    d.ellipse([p(x - br, y + GH / 2 + 1), p(x + br, y + GH / 2 + 2 * br + 1)], outline=GATE, width=int(1.8 * S))
    d.text(p(x + r + 3, body_top - 2), f"U{g['id']:02d}", font=font(9), fill=DIM)


def route(d, src, dst, net, color, width):
    sx, sy = src
    tx, ty = dst
    j = crc32(net.encode()) % 6
    yc = ty - 14 - j * 3.2
    if yc < sy + 6:
        yc = sy + 6
    path = [p(sx, sy), p(sx, yc), p(tx, yc), p(tx, ty)]
    d.line(path, fill=color, width=int(width * S), joint="curve")
    return (sx, yc)


def grid(d):
    for x in range(0, W, 20):
        d.line([p(x, 0), p(x, H)], fill=GRID_MAJOR if x % 100 == 0 else GRID, width=S if x % 100 else int(1.4 * S))
    for y in range(0, H, 20):
        d.line([p(0, y), p(W, y)], fill=GRID_MAJOR if y % 100 == 0 else GRID, width=S if y % 100 else int(1.4 * S))
    # border rulers
    d.rectangle([p(18, 18), p(W - 18, H - 18)], outline=DIM, width=int(1.5 * S))
    d.rectangle([p(26, 26), p(W - 26, H - 26)], outline=GRID_MAJOR, width=S)
    for i, x in enumerate(range(26, W - 26, 129)):
        d.text(p(x + 58, 4), str(i + 1), font=font(11), fill=DIM)
        d.text(p(x + 58, H - 17), str(i + 1), font=font(11), fill=DIM)
    for i, y in enumerate(range(26, H - 26, 160)):
        d.text(p(6, y + 74), "ABCDEFGHIJKL"[i], font=font(11), fill=DIM)
        d.text(p(W - 15, y + 74), "ABCDEFGHIJKL"[i], font=font(11), fill=DIM)


def nand_inset(d, ox, oy):
    """The 4-transistor NAND, drawn small, bottom-left."""
    d.text(p(ox, oy), "DETAIL U00 · NAND · 4T CMOS", font=font(13, True), fill=INK)
    oy += 30
    d.line([p(ox + 20, oy), p(ox + 200, oy)], fill=INK, width=int(2 * S))
    d.text(p(ox + 206, oy - 8), "VDD", font=font(11), fill=DIM)
    d.line([p(ox + 60, oy), p(ox + 60, oy + 70), p(ox + 160, oy + 70), p(ox + 160, oy)], fill=WIRE, width=int(1.8 * S))
    d.line([p(ox + 110, oy + 70), p(ox + 110, oy + 190)], fill=WIRE, width=int(1.8 * S))
    d.line([p(ox + 160, oy + 70), p(ox + 230, oy + 70)], fill=WIRE, width=int(1.8 * S))
    d.text(p(ox + 236, oy + 62), "Y", font=font(12, True), fill=INK)
    d.line([p(ox + 85, oy + 190), p(ox + 135, oy + 190)], fill=INK, width=int(2 * S))
    d.text(p(ox + 141, oy + 182), "GND", font=font(11), fill=DIM)
    for (cx, cy, kind, lbl, lx) in ((60, 30, "P", "A", ox - 6), (160, 30, "P", "B", ox + 196),
                                    (110, 105, "N", "A", ox - 6), (110, 155, "N", "B", ox - 6)):
        col = (255, 110, 140) if kind == "P" else (150, 220, 110)
        d.rectangle([p(ox + cx - 16, oy + cy - 12), p(ox + cx + 16, oy + cy + 12)], fill=BG, outline=col, width=int(1.8 * S))
        d.text(p(ox + cx - 4, oy + cy - 8), kind, font=font(12, True), fill=col)
        if lx < ox + cx:
            d.line([p(lx + 14, oy + cy), p(ox + cx - 16, oy + cy)], fill=WIRE_DIM, width=int(1.4 * S))
        else:
            d.line([p(ox + cx + 16, oy + cy), p(lx - 4, oy + cy)], fill=WIRE_DIM, width=int(1.4 * S))
        d.text(p(lx, oy + cy - 8), lbl, font=font(11), fill=DIM)


def title_block(d, x0, y0, x1, y1, stats):
    d.rectangle([p(x0, y0), p(x1, y1)], outline=DIM, width=int(1.5 * S))
    rows = [
        ("TITLE", "ALU_ADD8 · RIPPLE-CARRY"),
        ("LEVEL", "SWITCH-LEVEL CMOS"),
        ("CELLS", f"{stats['nands']} NAND2 · {stats['t']} T"),
        ("NETS", f"{stats['nets']} · DEPTH {stats['depth']}"),
        ("SIM", f"VERIFIED {stats['ok']:,}/{stats['total']:,} INPUTS"),
        ("REV", "0.4 · SHEET 1 OF ∞"),
    ]
    rh = (y1 - y0) / len(rows)
    for i, (k, v) in enumerate(rows):
        y = y0 + i * rh
        if i:
            d.line([p(x0, y), p(x1, y)], fill=GRID_MAJOR, width=S)
        d.text(p(x0 + 10, y + rh / 2 - 7), k, font=font(10), fill=DIM)
        d.text(p(x0 + 70, y + rh / 2 - 8), v, font=font(12, True), fill=INK)
    d.line([p(x0 + 62, y0), p(x0 + 62, y1)], fill=GRID_MAJOR, width=S)


def render(out: Path):
    c, a, b, cin, sums, cout, nands = netlist()
    ok, total = verify(c, sums, cout)
    if ok != total:
        raise SystemExit(f"adder FAILED {total - ok} of {total} cases; not drawing a lie")
    driver, pins, row, max_depth = layout(nands, a, b)

    base = Image.new("RGB", (W * S, H * S), BG)
    grid(ImageDraw.Draw(base))

    glow = Image.new("RGB", (W * S, H * S), (0, 0, 0))
    gd = ImageDraw.Draw(glow)

    carry_nets = {g["out"] for g in nands if g["id"] % 9 == 8} | {"CIN"}
    fan: dict[str, list] = {}
    for g in nands:
        ins, _ = gate_pins(g)
        for net, dst in zip(g["ins"], ins):
            if net in driver:
                _, src = gate_pins(driver[net])
            else:
                src = pins[net]
            hot = net in carry_nets
            j = route(gd, src, dst, net, CARRY if hot else WIRE, 2.4 if hot else 1.7)
            fan.setdefault(net, []).append(j)

    # output pins
    for k, s in enumerate(sums + [cout]):
        _, src = gate_pins(driver[s])
        gd.line([p(*src), p(src[0], 1575)], fill=CARRY if s == cout else WIRE, width=int(1.7 * S))

    # neon: blurred copy added under the sharp wires
    halo = glow.filter(ImageFilter.GaussianBlur(5 * S))
    base = ImageChops.add(base, halo)
    base = ImageChops.add(base, glow)
    d = ImageDraw.Draw(base)

    for net, js in fan.items():
        if len(js) > 1:
            for (x, y) in js:
                d.ellipse([p(x - 3, y - 3), p(x + 3, y + 3)], fill=CARRY if net in carry_nets else WIRE)
    for g in nands:
        draw_gate(d, g)

    for name, (x, y) in pins.items():
        d.rectangle([p(x - 7, y - 7), p(x + 7, y + 7)], outline=INK, width=int(1.5 * S))
        d.text(p(x - 9, y - 28), name, font=font(11, True), fill=INK)
    for k, s in enumerate(sums + [cout]):
        _, (x, _) = gate_pins(driver[s])
        label = "COUT" if s == cout else f"S{k}"
        d.rectangle([p(x - 7, 1575), p(x + 7, 1589)], outline=INK, width=int(1.5 * S))
        d.text(p(x - 9 if label != "COUT" else x - 15, 1594), label, font=font(11, True), fill=INK)

    # header
    d.text(p(52, 56), "ALU_ADD8", font=font(54, True), fill=INK)
    d.text(p(54, 122), "8-BIT RIPPLE-CARRY ADDER · BUILT FROM 288 TRANSISTORS", font=font(17), fill=DIM)
    d.text(p(54, 146), "NETLIST EXTRACTED FROM SIMULATION · NOT DRAWN BY HAND", font=font(13), fill=DIM)
    d.line([p(54, 178), p(330, 178)], fill=CARRY, width=int(3 * S))
    d.text(p(340, 170), "CARRY CHAIN · CRITICAL PATH", font=font(12, True), fill=CARRY)

    nets = len({g["out"] for g in nands}) + len(a) + len(b) + 1
    nand_inset(d, 60, 1640)
    title_block(d, 600, 1640, 1040, 1880,
                {"nands": len(nands), "t": len(c.transistors), "nets": nets, "depth": max_depth,
                 "ok": ok, "total": total})

    final = base.resize((W, H), Image.LANCZOS)
    final.save(out)
    base.save(out.with_name(out.stem + "@2x.png"))
    return len(nands), len(c.transistors), nets, max_depth, ok, total


if __name__ == "__main__":
    n, t, nets, depth, ok, total = render(HERE / "story.png")
    print(f"story.png: {n} NAND, {t} transistors, {nets} nets, depth {depth}, verified {ok}/{total}")
