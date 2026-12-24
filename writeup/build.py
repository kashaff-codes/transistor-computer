"""Build the write-up page from the real recordings.

    python writeup/build.py   -> docs/index.html (served by GitHub Pages)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import template_attack as ta  # noqa: E402

BIN = 20  # cycles averaged into one plotted point


def view(name, key, starts):
    rec = ta.load(name)
    assert key == rec["e"], (name, key)      # never plot a failed attack as a success
    p = rec["power"]
    return {"cycles": len(p), "starts": starts, "bits": format(key, "016b"),
            "mean": [round(sum(p[i:i + BIN]) / len(p[i:i + BIN])) for i in range(0, len(p), BIN)]}


templates, first = ta.profile(ta.load("rsa_65_17_3233.json"))
name = "rsa_2790_2753_3233.json"
r = ta.attack(ta.load(name)["power"], templates, first)
plain = view(name, r["e"], [s for s, k in zip(r["starts"], r["steps"]) if k == "S"])

ladder_templates, first = ta.profile_ladder(ta.load("rsa_ct_65_45213_3233.json"))
name = "rsa_ct_65_1013_3233.json"
r = ta.attack_ladder(ta.load(name)["power"], ladder_templates, first)
defended = view(name, r["e"], r["starts"])

data = {"bin": BIN, "plain": plain, "defended": defended,
        "zero": [round(v) for v in ladder_templates["0"]], "one": [round(v) for v in ladder_templates["1"]]}
html = (HERE / "template.html").read_text(encoding="utf-8")
assert html.count("__DATA__") == 1
out = HERE.parent / "docs" / "index.html"
out.write_text(html.replace("__DATA__", json.dumps(data, separators=(",", ":"))), encoding="utf-8", newline="\n")
print(out.name, out.stat().st_size, "bytes")
