"""Run with:  python -m unittest -v"""

import itertools
import unittest

import gates
from transistor import X, Circuit


def build(gate, n_inputs):
    c = Circuit()
    ins = [c.input(f"i{k}") for k in range(n_inputs)]
    out = gate(c, *ins)
    return c, ins, out


def run(c, ins, bits):
    c.set(**dict(zip(ins, bits)))
    c.settle()


class TruthTables(unittest.TestCase):
    CASES = {
        gates.nand: (2, lambda a, b: 1 - (a & b)),
        gates.not_: (1, lambda a: 1 - a),
        gates.and_: (2, lambda a, b: a & b),
        gates.or_: (2, lambda a, b: a | b),
        gates.nor: (2, lambda a, b: 1 - (a | b)),
        gates.xor: (2, lambda a, b: a ^ b),
        gates.xnor: (2, lambda a, b: 1 - (a ^ b)),
        gates.mux: (3, lambda s, a, b: b if s else a),
    }

    def test_every_gate_every_input(self):
        for gate, (n, expected) in self.CASES.items():
            c, ins, out = build(gate, n)
            for bits in itertools.product((0, 1), repeat=n):
                with self.subTest(gate=gate.__name__, inputs=bits):
                    run(c, ins, bits)
                    self.assertEqual(c.get(out), expected(*bits))


class TransistorCounts(unittest.TestCase):
    def count(self, gate, n):
        c, _, _ = build(gate, n)
        return len(c.transistors)

    def test_counts(self):
        self.assertEqual(self.count(gates.nand, 2), 4)
        self.assertEqual(self.count(gates.not_, 1), 4)  # NAND with tied inputs
        self.assertEqual(self.count(gates.xor, 2), 16)
        self.assertEqual(self.count(gates.full_adder, 3), 36)


class Adders(unittest.TestCase):
    def test_full_adder(self):
        c, ins, _ = build(lambda c, a, b, ci: None, 3)
        s, cout = gates.full_adder(c, *ins)
        for a, b, ci in itertools.product((0, 1), repeat=3):
            with self.subTest(a=a, b=b, cin=ci):
                run(c, ins, (a, b, ci))
                self.assertEqual(c.get(s) + 2 * c.get(cout), a + b + ci)

    def test_4_bit_ripple_adder_exhaustive(self):
        width = 4
        c = Circuit()
        a = [c.input(f"a{k}") for k in range(width)]
        b = [c.input(f"b{k}") for k in range(width)]
        cin = c.input("cin")
        sums, cout = gates.ripple_adder(c, a, b, cin)
        for x, y, ci in itertools.product(range(16), range(16), (0, 1)):
            bits = {f"a{k}": (x >> k) & 1 for k in range(width)}
            bits |= {f"b{k}": (y >> k) & 1 for k in range(width)}
            c.set(cin=ci, **bits)
            c.settle()
            got = sum(c.get(s) << k for k, s in enumerate(sums)) + (c.get(cout) << width)
            self.assertEqual(got, x + y + ci, f"{x} + {y} + {ci}")


class Physics(unittest.TestCase):
    def test_short_circuit_is_detected(self):
        # Wire two inputs straight together with an always-on transistor,
        # then drive them to opposite values.
        c = Circuit()
        a, b = c.input("a"), c.input("b")
        c.nmos("VDD", a, b)
        c.set(a=1, b=0)
        c.settle()
        mid = c.node()
        c.nmos("VDD", a, mid)
        c.settle()
        self.assertEqual(c.get(mid), X)

    def test_nand_latch_remembers(self):
        # Two cross-coupled NANDs: the first memory cell. Inputs are active-low.
        c = Circuit()
        s_n, r_n = c.input("s_n"), c.input("r_n")
        q, q_n = c.node("q"), c.node("q_n")
        # Wire the latch by hand so each NAND's output IS q / q_n.
        for out, x, fb in ((q, s_n, q_n), (q_n, r_n, q)):
            mid = c.node()
            c.pmos(x, "VDD", out)
            c.pmos(fb, "VDD", out)
            c.nmos(x, out, mid)
            c.nmos(fb, mid, "GND")

        c.set(s_n=0, r_n=1); c.settle()   # set
        self.assertEqual((c.get(q), c.get(q_n)), (1, 0))
        c.set(s_n=1, r_n=1); c.settle()   # hold
        self.assertEqual((c.get(q), c.get(q_n)), (1, 0))
        c.set(s_n=1, r_n=0); c.settle()   # reset
        self.assertEqual((c.get(q), c.get(q_n)), (0, 1))
        c.set(s_n=1, r_n=1); c.settle()   # hold
        self.assertEqual((c.get(q), c.get(q_n)), (0, 1))


if __name__ == "__main__":
    unittest.main()
