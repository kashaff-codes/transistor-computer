"""Render the SPA attack as an annotated power-trace image (story-sized).

    python diagrams/attack_plot.py [trace.json]   -> diagrams/attack.png
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from attack import MUL_WIDTH, attack_file  # noqa: E402

W, H, S = 1080, 1120, 2
BG = (8, 12, 20)
INK = (222, 230, 242)
DIM = (120, 140, 165)
TRACE = (90, 170, 255)
HUMP = (255, 180, 70)
KEY = (255, 90, 150)
OK = (80, 210, 130)
MONO = "C:/Windows/Fonts/consola.ttf"
MONOB = "C:/Windows/Fonts/consolab.ttf"


def font(sz, b=False):
    return ImageFont.truetype(MONOB if b else MONO, int(sz * S))


def p(x, y):
    return (int(x * S), int(y * S))


def render(path: Path, out: Path):
    r = attack_file(path)
    power, peaks = r["power"], r["peaks"]
    img = Image.new("RGB", (W * S, H * S), BG)
    d = ImageDraw.Draw(img)

    for gx in range(0, W, 30):
        d.line([p(gx, 150), p(gx, 760)], fill=(13, 22, 36), width=S)
    # header
    d.text(p(50, 44), "KEY RECOVERY BY POWER ANALYSIS", font=font(30, True), fill=INK)
    d.text(p(52, 92), f"target: our transistor CPU running RSA  ({r['file']})", font=font(14), fill=DIM)
    d.text(p(52, 114), f"public: n={r['n']}  m={r['m']}  ciphertext={r['ciphertext']}   secret exponent: ?",
           font=font(14), fill=DIM)

    # power trace
    x0, x1, yb, yt = 50, W - 50, 740, 180
    n = len(power)
    lo, hi = min(power), max(power)
    sx = (x1 - x0) / n
    sy = (yb - yt) / (hi - lo)
    pts = [p(x0 + i * sx, yb - (v - lo) * sy) for i, v in enumerate(power)]
    d.line(pts, fill=TRACE, width=S)
    d.text(p(x0, yt - 26), "power (node switches per clock cycle)", font=font(12), fill=DIM)

    # mark humps
    for k, pk in enumerate(peaks):
        cx = x0 + (pk + MUL_WIDTH / 2) * sx
        d.rectangle([p(x0 + pk * sx, yt), p(x0 + (pk + MUL_WIDTH) * sx, yb)],
                    outline=(60, 48, 24), width=S)
        d.ellipse([p(cx - 4, yt - 20), p(cx + 4, yt - 12)], fill=HUMP)
    d.text(p(x0, yb + 12), f"^ {len(peaks)} modular-multiply humps", font=font(13, True), fill=HUMP)

    # the deduction
    y = 800
    lines = [
        (f"{len(peaks)} humps  =  16 squares (one per exponent bit)  +  {r['weight']} multiplies", INK),
        (f"    => the exponent has Hamming weight {r['weight']}", HUMP),
        (f"    => keyspace collapses:  65536  ->  {r['weight_space']} exponents of weight {r['weight']}", INK),
        (f"the squaring rhythm breaks first at the top 1-bit  =>  bit {r['msb']}", HUMP),
        (f"check the survivors against the PUBLIC ciphertext {r['ciphertext']} ...", INK),
    ]
    for t, col in lines:
        d.text(p(60, y), t, font=font(16), fill=col)
        y += 32

    y += 14
    d.rectangle([p(50, y), p(W - 50, y + 90)], outline=KEY, width=S)
    status = "PRIVATE KEY" if r["true_e"] > 1000 else "SECRET EXPONENT"
    d.text(p(70, y + 16), f"RECOVERED {status}:", font=font(16, True), fill=DIM)
    d.text(p(70, y + 44), f"exponent = {r['e']}", font=font(30, True), fill=KEY if r["match"] else DIM)
    d.text(p(W - 300, y + 44), ("VERIFIED" if r["match"] else "FAIL"), font=font(24, True),
           fill=OK if r["match"] else (230, 80, 80))

    d.text(p(52, y + 112), "the fix: constant-time Montgomery ladder (always multiply) -> the humps become one flat rhythm",
           font=font(12), fill=DIM)
    img.resize((W, H), Image.LANCZOS).save(out)
    return r


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "traces" / "rsa_65_17_3233.json"
    r = render(src, HERE / "attack.png")
    print("recovered", r["e"], "match", r["match"], "->", HERE / "attack.png")
