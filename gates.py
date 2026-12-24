"""Layer 1: gates.

Rule of this file: `nand_into` is the ONLY function that touches transistors.
Every other gate is wired up from NAND gates and nothing else.

Each function adds parts to a Circuit and returns the name of its output node.
"""

from __future__ import annotations

from transistor import GND, VDD, Circuit


def nand(c: Circuit, a: str, b: str) -> str:
    """A NAND gate with a fresh output wire. See nand_into for the transistors."""
    return nand_into(c, a, b, c.node("nand"))


def nand_into(c: Circuit, a: str, b: str, out: str) -> str:
    """A NAND gate driving the existing wire `out` (needed for feedback loops,
    where a gate's output has to exist before the gate does).

    4 transistors: two PMOS in parallel pull up, two NMOS in series pull down.

            VDD   VDD
             |     |
        a -o|P   b-o|P
             |     |
             +--+--+------ out
                |
           a -|N
                |
           b -|N
                |
               GND
    """
    mid = c.node("nand_mid")
    c.pmos(a, VDD, out)
    c.pmos(b, VDD, out)
    c.nmos(a, out, mid)
    c.nmos(b, mid, GND)
    return out


def not_(c: Circuit, a: str) -> str:
    return nand(c, a, a)


def and_(c: Circuit, a: str, b: str) -> str:
    return not_(c, nand(c, a, b))


def or_(c: Circuit, a: str, b: str) -> str:
    # De Morgan: a OR b == NOT(NOT a AND NOT b)
    return nand(c, not_(c, a), not_(c, b))


def nor(c: Circuit, a: str, b: str) -> str:
    return not_(c, or_(c, a, b))


def xor(c: Circuit, a: str, b: str) -> str:
    # The classic 4-NAND XOR.
    m = nand(c, a, b)
    return nand(c, nand(c, a, m), nand(c, b, m))


def xnor(c: Circuit, a: str, b: str) -> str:
    return not_(c, xor(c, a, b))


def mux(c: Circuit, sel: str, a: str, b: str) -> str:
    """sel=0 -> a, sel=1 -> b."""
    return nand(c, nand(c, a, not_(c, sel)), nand(c, b, sel))


# ----- Layer 2: arithmetic, still nothing but NAND underneath --------------

def half_adder(c: Circuit, a: str, b: str) -> tuple[str, str]:
    """Returns (sum, carry)."""
    return xor(c, a, b), and_(c, a, b)


def full_adder(c: Circuit, a: str, b: str, cin: str) -> tuple[str, str]:
    """The 9-NAND full adder. Returns (sum, carry_out)."""
    n1 = nand(c, a, b)
    n2 = nand(c, a, n1)
    n3 = nand(c, b, n1)
    ab = nand(c, n2, n3)  # a XOR b
    n5 = nand(c, ab, cin)
    n6 = nand(c, ab, n5)
    n7 = nand(c, cin, n5)
    s = nand(c, n6, n7)  # a XOR b XOR cin
    cout = nand(c, n1, n5)
    return s, cout


def ripple_adder(c: Circuit, a: list[str], b: list[str], cin: str) -> tuple[list[str], str]:
    """Adds two little-endian bit lists (index 0 = least significant bit)."""
    if len(a) != len(b):
        raise ValueError("operands must be the same width")
    sums = []
    carry = cin
    for ai, bi in zip(a, b):
        s, carry = full_adder(c, ai, bi, carry)
        sums.append(s)
    return sums, carry
