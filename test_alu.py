"""Run with:  python -m unittest -v"""

import itertools
import random
import unittest

import alu
from emu import CPU
from isa import assemble

OPS = ["ADD", "ADC", "SUB", "SBC", "CMP", "AND", "OR", "XOR", "SHL", "SHR", "MOV"]


def expected(op, a, b, c):
    """What the golden model does: run the instruction on emu.CPU."""
    if op in ("SHL", "SHR"):
        src = f"LDI R0,{a}\nLDI R1,{c}\nSHR R1\n{op} R0\nHLT"  # SHR R1 loads C (R1 is 0 or 1)
    else:
        src = f"LDI R0,{a}\nLDI R1,{b}\nLDI R2,{c}\nSHR R2\n{op} R0,R1\nHLT"
    cpu = CPU(assemble(src)).run()
    return cpu.r[0], cpu.c, cpu.z


def check(tc, unit, op, a, b, c):
    y, cout, zero = alu.run(*unit, op, a, b, c)
    ey, ec, ez = expected(op, a, b, c)
    if op == "CMP":
        ey = a  # the ALU still produces a-b; the CPU just doesn't write it back
        y = a
    if op == "MOV":
        tc.assertEqual(y, ey, f"MOV b={b}")
        return
    tc.assertEqual((y, cout, zero), (ey, ec, ez), f"{op} a={a} b={b} c={c}")


class ALU8(unittest.TestCase):
    unit = alu.build(8)

    def test_edge_cases(self):
        edges = [0, 1, 0x7F, 0x80, 0xFE, 0xFF, 0x55, 0xAA]
        for op, a, b, c in itertools.product(OPS, edges, edges, (0, 1)):
            check(self, self.unit, op, a, b, c)

    def test_random(self):
        rng = random.Random(42)
        for _ in range(3000):
            check(self, self.unit, rng.choice(OPS), rng.randrange(256), rng.randrange(256), rng.randint(0, 1))

    def test_size(self):
        print(f"\n    8-bit ALU: {len(self.unit[0].transistors):,} transistors", end=" ")


class ALU4Exhaustive(unittest.TestCase):
    """4-bit build of the same design, every op x every input."""

    def test_everything(self):
        unit = alu.build(4)
        for op, a, b, c in itertools.product(OPS, range(16), range(16), (0, 1)):
            y, cout, zero = alu.run(*unit, op, a, b, c)
            # 4-bit reference with the ISA's rules
            if op in ("ADD", "ADC"):
                s = a + b + (c if op == "ADC" else 0); ey, ec = s & 15, s >> 4
            elif op in ("SUB", "SBC", "CMP"):
                d = a - b - (c if op == "SBC" else 0); ey, ec = d & 15, int(d < 0)
            elif op in ("AND", "OR", "XOR"):
                ey, ec = (a & b, a | b, a ^ b)[["AND", "OR", "XOR"].index(op)], c
            elif op == "SHL":
                ey, ec = ((a << 1) | c) & 15, a >> 3
            elif op == "SHR":
                ey, ec = (a >> 1) | (c << 3), a & 1
            else:
                ey, ec = b, c
            self.assertEqual((y, cout, zero), (ey, ec, int(ey == 0)), f"{op} {a} {b} {c}")


if __name__ == "__main__":
    unittest.main()
