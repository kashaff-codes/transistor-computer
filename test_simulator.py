"""The fast simulator must agree with the slow reference, node for node.

Run with:  python -m unittest -v

One deliberate difference: in the reference, VDD and GND are ordinary nodes,
so a short inside one gate marks every node touching VDD as X. In the fast
simulator the rails are ideal sources and only the shorted gate goes X, which
is closer to real hardware. The random circuits here never short, so the two
must match exactly.
"""

import random
import unittest

import gates
from reference_sim import ReferenceCircuit
from transistor import Circuit


def random_nand_network(c, rng, n_inputs, n_gates):
    signals = [c.input(f"i{k}") for k in range(n_inputs)]
    for _ in range(n_gates):
        a, b = rng.choice(signals), rng.choice(signals)
        signals.append(gates.nand(c, a, b))
    return signals[:n_inputs]


def cross_coupled_latches(c, n):
    ins = []
    for k in range(n):
        s_n, r_n = c.input(f"s{k}"), c.input(f"r{k}")
        q, q_n = c.node("q"), c.node("q_n")
        for out, x, fb in ((q, s_n, q_n), (q_n, r_n, q)):
            mid = c.node()
            c.pmos(x, "VDD", out)
            c.pmos(fb, "VDD", out)
            c.nmos(x, out, mid)
            c.nmos(fb, mid, "GND")
        ins += [s_n, r_n]
    return ins


class MatchesReference(unittest.TestCase):
    def assert_same_run(self, build, input_sequence):
        fast, ref = Circuit(), ReferenceCircuit()
        ins = build(fast)
        self.assertEqual(build(ref), ins)
        for step, bits in enumerate(input_sequence):
            assignment = dict(zip(ins, bits))
            fast.set(**assignment)
            ref.set(**assignment)
            fast.settle()
            ref.settle()
            self.assertEqual(fast.values, ref.values, f"differs after input step {step}")

    def test_random_nand_networks(self):
        rng = random.Random(1234)
        for trial in range(200):
            n_inputs = rng.randint(1, 6)
            n_gates = rng.randint(1, 40)
            seed = rng.random()
            build = lambda c: random_nand_network(c, random.Random(seed), n_inputs, n_gates)
            seq = [[rng.randint(0, 1) for _ in range(n_inputs)] for _ in range(12)]
            with self.subTest(trial=trial):
                self.assert_same_run(build, seq)

    def test_latches_with_memory(self):
        rng = random.Random(99)
        # Only legal latch inputs: never assert set and reset together, and
        # never release both at once (a real race on real hardware too).
        seq, state = [], [1, 1] * 3
        for _ in range(60):
            k = rng.randrange(3)
            pulse = rng.choice(([0, 1], [1, 0]))
            state[2 * k: 2 * k + 2] = pulse
            seq.append(list(state))
            state[2 * k: 2 * k + 2] = [1, 1]
            seq.append(list(state))
        self.assert_same_run(lambda c: cross_coupled_latches(c, 3), seq)


class PowerMeter(unittest.TestCase):
    def test_no_change_no_power(self):
        c = Circuit()
        a, b = c.input("a"), c.input("b")
        gates.xor(c, a, b)
        c.settle()
        c.set(a=1)
        self.assertGreater(c.settle(), 0)
        c.set(a=1)  # same value again: nothing should switch
        self.assertEqual(c.settle(), 0)

    def test_power_depends_on_data(self):
        # Adding 0+0 -> 0+1 flips far less than 0+0 -> 255+1 (a full carry ripple).
        def adder():
            c = Circuit()
            a = [c.input(f"a{k}") for k in range(8)]
            b = [c.input(f"b{k}") for k in range(8)]
            gates.ripple_adder(c, a, b, c.input("cin"))
            c.settle()
            return c

        small = adder()
        small.set(b0=1)
        big = adder()
        big.set(b0=1, **{f"a{k}": 1 for k in range(8)})
        self.assertLess(small.settle(), big.settle())


if __name__ == "__main__":
    unittest.main()
