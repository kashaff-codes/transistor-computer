"""The constant-time ladder must (1) compute RSA correctly and (2) do the SAME
number of modular multiplies for every key -- that's what kills the attack.

Run with:  python -m unittest -v
"""

import random
import unittest
from pathlib import Path

from emu import CPU
from isa import assemble

CT = assemble((Path(__file__).parent / "programs" / "rsa_ct.asm").read_text())


def run(m, e, n):
    ram = {0: n & 0xFF, 1: n >> 8, 2: e & 0xFF, 3: e >> 8, 4: m & 0xFF, 5: m >> 8}
    cpu = CPU(CT, ram).run()
    return cpu.ram[6] | cpu.ram[7] << 8, cpu


class ConstantTime(unittest.TestCase):
    def test_correct(self):
        n, e, d = 3233, 17, 2753
        for m in (0, 1, 2, 65, 1234, 3232):
            self.assertEqual(run(m, e, n)[0], pow(m, e, n), f"enc {m}")
            self.assertEqual(run(pow(m, e, n), d, n)[0], m, f"dec {m}")

    def test_random(self):
        primes = [p for p in range(3, 182) if all(p % k for k in range(2, p))]
        rng = random.Random(3)
        for _ in range(20):
            p, q = rng.sample(primes, 2)
            n = p * q
            if n >= 32768:
                continue
            m, e = rng.randrange(n), rng.randrange(1, 65536)
            self.assertEqual(run(m, e, n)[0], pow(m, e, n))

    def test_mulmod_count_is_key_independent(self):
        """The whole point: the number of CALLs (mulmods) must not depend on e."""
        counts = set()
        for e in (1, 17, 255, 2753, 65535, 0b1010101010101010, 0b1111111111111111):
            _, cpu = run(65, e, 3233)
            counts.add(sum(1 for op in cpu.trace if op == 14))
        self.assertEqual(len(counts), 1, f"mulmod count leaks: {counts}")
        # ladder: 16 bits x (1 multiply + 1 square + 2 cswap calls) -- but cswap
        # is not a mulmod; expect 16 x 2 = 32 mulmods plus 0. Just assert constant.
        self.assertEqual(counts.pop() >= 32, True)


if __name__ == "__main__":
    unittest.main()
