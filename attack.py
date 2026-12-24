"""Simple Power Analysis on the RSA trace (after Kocher et al., 1996).

Target: OUR transistor CPU running OUR toy RSA (programs/rsa.asm). The point is
to show WHY naive square-and-multiply leaks the key through power, so the next
step (a constant-time version) can shut the leak off.

The leak. Square-and-multiply does one modular multiply ("square") for every
exponent bit, plus a SECOND one ("multiply") only on the 1-bits. Each modular
multiply is a long, busy subroutine (mulmod), so the power trace is a row of
tall humps. Two things fall straight out of that row of humps:

  * how MANY humps there are  -> 16 (one square per bit) + (number of 1-bits).
    So the hump count hands the attacker the exponent's Hamming weight.
  * the SPACING of the humps. While the exponent's leading bits are 0 the chip
    only squares, at a perfectly steady rhythm. The first time that rhythm breaks
    is the exponent's top 1-bit.

The Hamming weight alone collapses the key from 2^16 (65536) possibilities to a
few dozen. Then the attacker uses the ONE extra thing they already have -- the
public ciphertext -- and checks the handful of candidates against it. Exactly
one matches. Key recovered.

NOTE: this was the first attempt and it is weak. On shuffled power find_humps()
still reports nearly as many humps, so much of the count is just the length of the
recording. template_attack.py is the attack that really reads the signal.

The attacker here uses only: the per-cycle power numbers, the public modulus n,
the public message m, the public ciphertext, and the public fact that the loop
runs over 16 bits. The exponent is never looked at; it is reconstructed.
"""

from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).parent
LOOP_BITS = 16          # the exponent loop runs over 16 bits (public algorithm fact)
MUL_WIDTH = 560         # matched-filter width ~ one mulmod
MIN_GAP = 620           # real mulmods are never closer than this (min observed 643)


def find_humps(power, expected_max=2 * LOOP_BITS):
    """Locate the mulmod humps by matched-filtering the power with a boxcar the
    width of one mulmod, then picking non-overlapping peaks. Robust to the
    data-dependent per-cycle noise, which a single operation's amplitude can't
    beat."""
    pre = [0]
    for x in power:
        pre.append(pre[-1] + x)
    energy = [pre[min(len(power), i + MUL_WIDTH)] - pre[i] for i in range(len(power))]
    # greedy: take the highest-energy window, suppress everything within one
    # mulmod period of it, repeat. MIN_GAP > a long mulmod's internal second
    # bump, so one mulmod can't be counted twice, but two real mulmods (>=643
    # apart) both survive.
    peaks = []
    for i in sorted(range(len(energy)), key=lambda j: -energy[j]):
        if all(abs(i - j) >= MIN_GAP for j in peaks):
            peaks.append(i)
        if len(peaks) >= expected_max:
            break
    peaks.sort()
    # drop any trailing weak peaks that aren't real humps (energy well below median)
    med = sorted(energy[p] for p in peaks)[len(peaks) // 2]
    peaks = [p for p in peaks if energy[p] > 0.6 * med]
    return peaks


def leading_zeros(peaks):
    """Count the squares that sit on the steady leading rhythm (the exponent's
    leading 0-bits). The rhythm is the most common early gap."""
    gaps = [peaks[i + 1] - peaks[i] for i in range(len(peaks) - 1)]
    if not gaps:
        return 0
    period = sorted(gaps)[len(gaps) // 2]    # modal square-to-square step
    z = 0
    for g in gaps:
        if abs(g - period) <= 0.1 * period:
            z += 1
        else:
            break
    return z


def recover(power, n, m, ciphertext):
    peaks = find_humps(power)
    weight = len(peaks) - LOOP_BITS          # extra humps beyond one-square-per-bit
    weight = max(1, weight)
    zeros = leading_zeros(peaks)
    msb = LOOP_BITS - 1 - zeros              # top 1-bit position (0 = LSB)

    # candidates: all exponents of this Hamming weight. The rhythm-implied top
    # bit just orders them so the likely key is tried first (and shrinks the set
    # when the top bit is trusted); the public ciphertext is the final judge.
    all_combos = list(combinations(range(LOOP_BITS), weight))
    full_space = len(all_combos)
    with_msb = [sum(1 << b for b in c) for c in all_combos if max(c) == msb]
    rest = sorted(sum(1 << b for b in c) for c in all_combos if max(c) != msb)
    # smallest-first within the top-bit group, so the canonical exponent is found
    # before a larger equivalent one when the top bit is right.
    candidates = sorted(with_msb) + rest

    for tried, e in enumerate(candidates, 1):
        if pow(m, e, n) == ciphertext:        # a key that actually decrypts
            return {"e": e, "weight": weight, "msb": msb, "peaks": peaks,
                    "candidates": len(with_msb), "tried": tried, "full_space": 1 << LOOP_BITS,
                    "weight_space": full_space, "ok": True}
    return {"e": None, "weight": weight, "msb": msb, "peaks": peaks,
            "candidates": len(with_msb), "tried": len(candidates), "full_space": 1 << LOOP_BITS,
            "weight_space": full_space, "ok": False}


def attack_file(path: Path):
    d = json.loads(path.read_text())
    r = recover(d["power"], d["n"], d["m"], d["result"])
    # success = the recovered exponent actually decrypts (a working key). It may
    # be the literal secret, or an equivalent one (e == secret mod the group
    # order) -- cryptographically just as total a break.
    works = r["e"] is not None and pow(d["m"], r["e"], d["n"]) == d["result"]
    r.update(file=path.name, n=d["n"], m=d["m"], ciphertext=d["result"], true_e=d["e"],
             power=d["power"], match=works, literal=r["e"] == d["e"])
    return r


if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "traces" / "rsa_65_17_3233.json"
    r = attack_file(path)
    print(f"target: {r['file']}")
    print(f"public: n={r['n']}  m={r['m']}  ciphertext={r['ciphertext']}   (exponent is SECRET)")
    print(f"power trace -> {len(r['peaks'])} mulmod humps")
    print(f"  => Hamming weight of exponent = {r['weight']}")
    print(f"  => top 1-bit at position {r['msb']} (value {1 << r['msb']})")
    print(f"keyspace: 65536 -> {r['weight_space']} (same weight) -> {r['candidates']} (with that top bit)")
    print(f"confirm against the public ciphertext ({r['tried']} candidate(s) tried)...")
    print(f"recovered exponent = {r['e']}   actual secret = {r['true_e']}", end="")
    print("  (exact)" if r["literal"] else ("  (equivalent key: decrypts identically)" if r["match"] else ""))
    print("*** WORKING KEY RECOVERED FROM POWER ***" if r["match"] else "failed")
