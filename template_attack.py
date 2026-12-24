"""Template power attack: read a secret exponent straight off one recording.

attack.py estimates how many multiplies ran and then guesses keys. This attack
reads the key itself, bit by bit, in two steps:

  1. Profile. The attacker owns an identical chip and records it once with a key
     they chose (17). From that they learn what the power looks like around the
     start of a SQUARE and around the start of a MULTIPLY.
  2. Attack. On one recording of the victim, walk forward from one start to the
     next, asking which of the two patterns fits best. A square followed by a
     multiply is a 1 bit; a square alone is a 0 bit.

It also breaks the constant-time ladder (rsa_ct.asm). The ladder does the same
work for every key, so counting fails, but its swap mask is 0x00 for a 0 bit and
0xFF for a 1 bit, and those switch different numbers of transistors.

After Chari, Rao and Rohatgi, "Template Attacks" (2002). Only the profiling
recording's instruction log is used. The victim's log is never read.

    python template_attack.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
TRACES = HERE / "traces"
BITS = 16
BEFORE, AFTER = 30, 24      # cycles of power kept around each start
STEP = (600, 1000)          # a new square or multiply starts this many cycles later
CALL = 14                   # opcode, used only on the attacker's own recording


def load(name):
    return json.loads((TRACES / name).read_text())


def steps(e):
    """The squares and multiplies the leaky program does for exponent e."""
    return "".join("SM" if b == "1" else "S" for b in format(e, f"0{BITS}b"))


def profile(rec):
    """Average power around each kind of start, from a recording with a known key."""
    p = rec["power"]
    starts = [i for i, op in enumerate(rec["opcodes"]) if op == CALL]
    kinds = steps(rec["e"])
    assert len(starts) == len(kinds)
    out = {}
    for kind in "SM":
        cuts = [p[s - BEFORE:s + AFTER] for s, k in zip(starts, kinds) if k == kind]
        out[kind] = [sum(col) / len(col) for col in zip(*cuts)]
    return out, starts[0]


def misfit(power, start, template):
    cut = power[start - BEFORE:start + AFTER]
    return sum((a - b) ** 2 for a, b in zip(cut, template)) / len(template)


def read_steps(power, templates, first):
    """Walk the victim's power trace. Returns the steps and where each starts."""
    found, starts = "S", [first]
    while True:
        lo, hi = starts[-1] + STEP[0], min(starts[-1] + STEP[1], len(power) - STEP[0])
        options = [(misfit(power, s, t), s, k) for s in range(lo, hi) for k, t in templates.items()]
        if not options:
            return found, starts
        _, start, kind = min(options)
        found, starts = found + kind, starts + [start]


def key_from(found):
    """Turn S/M steps into an exponent, or None if they make no sense."""
    if "MM" in found or found.count("S") != BITS:
        return None
    return int(found.replace("SM", "1").replace("S", "0"), 2)


def attack(power, templates, first):
    found, starts = read_steps(power, templates, first)
    return {"steps": found, "starts": starts, "e": key_from(found)}


# --- the constant-time ladder ---------------------------------------------

SWAP_BEFORE, SWAP_AFTER = 20, 45
ROUND = (1250, 2000)        # cycles from one key bit's swap to the next


def swap_starts(rec):
    """Start of the first swap for each key bit (swap, multiply, square, swap back)."""
    return [i for i, op in enumerate(rec["opcodes"]) if op == CALL][::4]


def profile_ladder(rec):
    p, starts, out = rec["power"], swap_starts(rec), {}
    bits = format(rec["e"], f"0{BITS}b")
    assert len(starts) == BITS
    for bit in "01":
        cuts = [p[s - SWAP_BEFORE:s + SWAP_AFTER] for s, b in zip(starts, bits) if b == bit]
        out[bit] = [sum(col) / len(col) for col in zip(*cuts)]
    return out, starts[0]


def attack_ladder(power, templates, first):
    def fit(s, t):
        cut = power[s - SWAP_BEFORE:s + SWAP_AFTER]
        return sum((a - b) ** 2 for a, b in zip(cut, t)) / len(t)

    bits, starts = min("01", key=lambda b: fit(first, templates[b])), [first]
    while len(bits) < BITS:
        lo, hi = starts[-1] + ROUND[0], min(starts[-1] + ROUND[1], len(power) - SWAP_AFTER)
        options = [(fit(s, t), s, b) for s in range(lo, hi) for b, t in templates.items()]
        if not options:
            return {"e": None, "starts": starts}
        _, start, bit = min(options)
        bits, starts = bits + bit, starts + [start]
    return {"e": int(bits, 2), "starts": starts}


if __name__ == "__main__":
    templates, first = profile(load("rsa_65_17_3233.json"))
    for name in ("rsa_2790_2753_3233.json", "dh_2_1013_2357.json"):
        rec = load(name)
        r = attack(rec["power"], templates, first)
        print(f"{name}\n  steps read : {r['steps']}\n  key read   : {r['e']}   real key: {rec['e']}"
              f"   {'EXACT' if r['e'] == rec['e'] else 'WRONG'}")

    print("\nThe constant-time ladder, profiled with key 45213:")
    templates, first = profile_ladder(load("rsa_ct_65_45213_3233.json"))
    for e in (17, 1013, 2753):
        rec = load(f"rsa_ct_65_{e}_3233.json")
        r = attack_ladder(rec["power"], templates, first)
        right = sum(a == b for a, b in zip(r["starts"], swap_starts(rec)))
        print(f"  key read: {r['e']}   real key: {rec['e']}   swaps located exactly: {right}/{BITS}")
