"""Run with:  python -m unittest -v"""

import random
import unittest

import memory
from reference_sim import ReferenceCircuit
from transistor import Circuit


def value(c, bits):
    v = 0
    for k, b in enumerate(bits):
        bit = c.get(b)
        if bit not in (0, 1):
            return None
        v |= bit << k
    return v


class Latch(unittest.TestCase):
    def test_transparent_then_holds(self):
        c = Circuit()
        d, en = c.input("d"), c.input("en")
        q = memory.d_latch(c, d, en)
        for bit in (1, 0, 1):
            c.set(en=1, d=bit); c.settle()
            self.assertEqual(c.get(q), bit, "transparent: q follows d")
            c.set(en=0); c.settle()
            c.set(d=1 - bit); c.settle()
            self.assertEqual(c.get(q), bit, "closed: q ignores d")

    def test_size(self):
        c = Circuit()
        memory.d_latch(c, c.input("d"), c.input("en"))
        self.assertEqual(len(c.transistors), 5 * 4)


class FlipFlop(unittest.TestCase):
    def setUp(self):
        self.c = Circuit()
        self.c.input("d"); self.c.input("clk")
        self.q = memory.dff(self.c, "d", "clk")
        self.c.settle()

    def edge(self):
        memory.tick(self.c)

    def test_only_changes_on_rising_edge(self):
        c, q = self.c, self.q
        c.set(d=1); c.settle()
        self.assertNotEqual(c.get(q), 1, "must not change before the edge")
        self.edge()
        self.assertEqual(c.get(q), 1)
        c.set(d=0); c.settle()
        self.assertEqual(c.get(q), 1, "d changed with clk low: no effect yet")
        c.set(clk=1); c.settle()
        self.assertEqual(c.get(q), 0)
        c.set(d=1); c.settle()
        self.assertEqual(c.get(q), 0, "d changed with clk high: still no effect")
        c.set(clk=0); c.settle()
        self.assertEqual(c.get(q), 0, "falling edge does nothing")
        self.edge()
        self.assertEqual(c.get(q), 1)


class Register(unittest.TestCase):
    def test_load_and_hold(self):
        c = Circuit()
        d = [c.input(f"d{k}") for k in range(8)]
        load, clk = c.input("load"), c.input("clk")
        q = memory.register(c, d, load, clk)
        rng = random.Random(7)
        stored = None
        for _ in range(40):
            v, ld = rng.randrange(256), rng.random() < 0.5 or stored is None
            c.set(load=int(ld), **{f"d{k}": (v >> k) & 1 for k in range(8)})
            c.settle()
            memory.tick(c)
            if ld:
                stored = v
            self.assertEqual(value(c, q), stored)


class ShiftRegister(unittest.TestCase):
    """Flip-flops in a chain: each takes the previous one's old value.
    If a value raced through two flops in one edge, this would fail."""

    def test_shift(self):
        c = Circuit()
        din, clk = c.input("din"), c.input("clk")
        stages, prev = [], din
        for _ in range(6):
            prev = memory.dff(c, prev, clk)
            stages.append(prev)
        pattern = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0]
        for i, bit in enumerate(pattern):
            c.set(din=bit); c.settle()
            memory.tick(c)
            for k, s in enumerate(stages):
                if i - k >= 0:
                    self.assertEqual(c.get(s), pattern[i - k], f"edge {i}, stage {k}")


class Counter(unittest.TestCase):
    def build(self, cls=Circuit, width=4):
        c = cls()
        clk, reset = c.input("clk"), c.input("reset")
        zero, one = c.input("zero"), c.input("one")
        c.set(one=1)
        q = memory.counter(c, width, clk, reset, zero, one)
        c.settle()
        return c, q

    def test_reset_then_count_and_wrap(self):
        c, q = self.build()
        c.set(reset=1); c.settle(); memory.tick(c)
        self.assertEqual(value(c, q), 0)
        c.set(reset=0); c.settle()
        for n in range(1, 40):
            memory.tick(c)
            self.assertEqual(value(c, q), n % 16)

    def test_reset_mid_count(self):
        c, q = self.build()
        c.set(reset=1); c.settle(); memory.tick(c)
        c.set(reset=0); c.settle()
        for _ in range(5):
            memory.tick(c)
        c.set(reset=1); c.settle(); memory.tick(c)
        self.assertEqual(value(c, q), 0)

    def test_matches_reference_simulator(self):
        fast, qf = self.build(Circuit, 3)
        ref, qr = self.build(ReferenceCircuit, 3)
        for c in (fast, ref):
            c.set(reset=1); c.settle(); memory.tick(c)
            c.set(reset=0); c.settle()
        for _ in range(10):
            memory.tick(fast)
            memory.tick(ref)
            self.assertEqual(fast.values, ref.values)


if __name__ == "__main__":
    unittest.main()
