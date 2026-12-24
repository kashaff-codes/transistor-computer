"""Layer 4: the ALU. NAND gates only (via gates.py).

Inputs : a[], b[] (little-endian), cin (the C flag), and control wires:
         sel0..2 picks the result, sub flips the adder into a subtractor,
         use_c feeds the carry flag into the adder (ADC / SBC).
Outputs: y[], cout (new C flag), zero (new Z flag).

Subtraction is addition: a - b = a + NOT(b) + 1. The C flag means "borrow"
after a subtract (ISA.md), so the adder's carry is inverted on the way in and out.
"""

from __future__ import annotations

from gates import mux, nand, not_, or_, ripple_adder, xor, and_
from transistor import Circuit

# sel value for each result source
SEL = {"add": 0, "and": 1, "or": 2, "xor": 3, "shl": 4, "shr": 5, "pass": 6}

# instruction -> (sel, sub, use_c)
CONTROL = {
    "ADD": (0, 0, 0), "ADC": (0, 0, 1), "SUB": (0, 1, 0), "SBC": (0, 1, 1), "CMP": (0, 1, 0),
    "AND": (1, 0, 0), "OR": (2, 0, 0), "XOR": (3, 0, 0),
    "SHL": (4, 0, 0), "SHR": (5, 0, 0), "MOV": (6, 0, 0),
}


def mux8(c: Circuit, sel: list[str], ins: list[str]) -> str:
    level = ins
    for s in sel:
        level = [mux(c, s, level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def or_tree(c: Circuit, xs: list[str]) -> str:
    while len(xs) > 1:
        xs = [or_(c, xs[i], xs[i + 1]) if i + 1 < len(xs) else xs[i] for i in range(0, len(xs), 2)]
    return xs[0]


def alu(c: Circuit, a: list[str], b: list[str], cin: str,
        sel: list[str], sub: str, use_c: str):
    w = len(a)
    # adder / subtractor
    b2 = [xor(c, bi, sub) for bi in b]
    adder_cin = mux(c, use_c, sub, xor(c, cin, sub))
    sums, raw_cout = ripple_adder(c, a, b2, adder_cin)
    add_c = xor(c, raw_cout, sub)
    # logic
    ands = [and_(c, ai, bi) for ai, bi in zip(a, b)]
    ors = [or_(c, ai, bi) for ai, bi in zip(a, b)]
    xors = [xor(c, ai, bi) for ai, bi in zip(a, b)]
    # shifts through carry (just wiring)
    shl = [cin] + a[:-1]
    shr = a[1:] + [cin]

    y = [mux8(c, sel, [sums[i], ands[i], ors[i], xors[i], shl[i], shr[i], b[i], b[i]])
         for i in range(w)]
    cout = mux8(c, sel, [add_c, cin, cin, cin, a[-1], a[0], cin, cin])
    zero = not_(c, or_tree(c, y))
    return y, cout, zero


def build(width: int = 8):
    """A standalone ALU with named inputs a0.., b0.., cin, s0..s2, sub, usec."""
    c = Circuit()
    a = [c.input(f"a{k}") for k in range(width)]
    b = [c.input(f"b{k}") for k in range(width)]
    cin = c.input("cin")
    sel = [c.input(f"s{k}") for k in range(3)]
    sub, use_c = c.input("sub"), c.input("usec")
    y, cout, zero = alu(c, a, b, cin, sel, sub, use_c)
    return c, y, cout, zero


def run(c, y, cout, zero, op: str, av: int, bv: int, cv: int):
    s, sub, use_c = CONTROL[op]
    w = len(y)
    bits = {f"a{k}": (av >> k) & 1 for k in range(w)} | {f"b{k}": (bv >> k) & 1 for k in range(w)}
    bits |= {f"s{k}": (s >> k) & 1 for k in range(3)}
    c.set(cin=cv, sub=sub, usec=use_c, **bits)
    c.settle()
    return sum(c.get(n) << k for k, n in enumerate(y)), c.get(cout), c.get(zero)
