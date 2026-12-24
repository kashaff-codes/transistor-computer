"""Before/after the defense, as one story-sized image.

Top    = leaky RSA: the humps are readable, the key falls out.
Bottom = constant-time Montgomery ladder: 32 identical humps for EVERY key,
         so counting them says nothing. (template_attack.py still breaks it.)

    python diagrams/defense_plot.py   -> diagrams/defense.png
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


def panel(d, r, x0, x1, yt, yb, accent, caption):
    power, peaks = r["power"], r["peaks"]
    n = len(power)
    lo, hi = min(power), max(power)
    sx = (x1 - x0) / n
    sy = (yb - yt) / (hi - lo)
    for k, pk in enumerate(peaks):
        d.rectangle([p(x0 + pk * sx, yt), p(x0 + (pk + MUL_WIDTH) * sx, yb)],
                    outline=(60, 48, 24), width=S)
        cx = x0 + (pk + MUL_WIDTH / 2) * sx
        d.ellipse([p(cx - 4, yt - 18), p(cx + 4, yt - 10)], fill=accent)
    pts = [p(x0 + i * sx, yb - (v - lo) * sy) for i, v in enumerate(power)]
    d.line(pts, fill=TRACE, width=S)
    d.text(p(x0, yb + 10), caption, font=font(13, True), fill=accent)


def render(leaky: Path, ct: Path, out: Path):
    rl = attack_file(leaky)
    rc = attack_file(ct)
    img = Image.new("RGB", (W * S, H * S), BG)
    d = ImageDraw.Draw(img)

    d.text(p(50, 40), "SIDE-CHANNEL: BREAK, THEN FIX", font=font(30, True), fill=INK)
    d.text(p(52, 88), "same attack, same transistor CPU, same key (e=17) -- only the algorithm changes",
           font=font(14), fill=DIM)

    # top: leaky
    d.text(p(52, 140), "BEFORE  -  square-and-multiply (multiply only on 1-bits)", font=font(15, True), fill=INK)
    panel(d, rl, 50, W - 50, 190, 420, HUMP,
          f"{len(rl['peaks'])} humps = 16 squares + {rl['weight']} multiplies  ->  weight {rl['weight']}  ->  key = {rl['e']}")
    d.text(p(52, 452), f"attacker recovers the exponent: {rl['e']}   "
           + ("[VERIFIED]" if rl["match"] else "[fail]"),
           font=font(16, True), fill=OK if rl["match"] else (230, 80, 80))

    # bottom: constant-time
    d.text(p(52, 560), "AFTER  -  constant-time Montgomery ladder (always 1 square + 1 multiply)",
           font=font(15, True), fill=INK)
    panel(d, rc, 50, W - 50, 610, 840, (120, 140, 165),
          f"{len(rc['peaks'])} humps, EVERY key  ->  weight always {rc['weight']}  ->  counting tells the attacker nothing")
    guess = rc["e"] if rc["e"] is not None else "0xFFFF (all-ones guess)"
    d.text(p(52, 872), f"attacker's best guess: {guess}   [WRONG -- real key is {rc['true_e']}]",
           font=font(16, True), fill=(230, 80, 80))

    y = 960
    d.rectangle([p(50, y), p(W - 50, y + 120)], outline=OK, width=S)
    d.text(p(70, y + 18), "WHY COUNTING FAILS", font=font(15, True), fill=OK)
    for i, t in enumerate([
        "the leak was the COUNT of multiplies, which depended on the key's 1-bits.",
        "the ladder does one multiply and one square per bit no matter what the bit is;",
        "this stops counting only: template_attack.py still reads the key from the swap.",
    ]):
        d.text(p(70, y + 44 + i * 24), t, font=font(13), fill=INK)

    img.resize((W, H), Image.LANCZOS).save(out)
    return rl, rc


if __name__ == "__main__":
    T = HERE.parent / "traces"
    rl, rc = render(T / "rsa_65_17_3233.json", T / "rsa_ct_65_17_3233.json", HERE / "defense.png")
    print("leaky recovered", rl["e"], "| ct recovered", rc["e"], "(should be None/wrong) ->", HERE / "defense.png")
