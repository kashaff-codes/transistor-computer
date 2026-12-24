"""Run with:  python -m unittest -v"""

import random
import unittest
from pathlib import Path

from emu import CPU
from isa import assemble

RSA = assemble((Path(__file__).parent / "programs" / "rsa.asm").read_text())


def run(src, ram=None):
    return CPU(assemble(src), ram).run()


def rsa(m, e, n):
    ram = {0: n & 0xFF, 1: n >> 8, 2: e & 0xFF, 3: e >> 8, 4: m & 0xFF, 5: m >> 8}
    cpu = CPU(RSA, ram).run()
    return cpu.ram[6] | cpu.ram[7] << 8, cpu


class Instructions(unittest.TestCase):
    def test_add_carry_chain(self):  # 0x01FF + 0x0001 as two bytes
        c = run("LDI R0,0xFF\nLDI R1,0x01\nLDI R2,1\nLDI R3,0\nADD R0,R2\nADC R1,R3\nHLT")
        self.assertEqual((c.r[0], c.r[1], c.c), (0x00, 0x02, 0))

    def test_sub_borrow_chain(self):  # 0x0100 - 0x0001
        c = run("LDI R0,0\nLDI R1,1\nLDI R2,1\nLDI R3,0\nSUB R0,R2\nSBC R1,R3\nHLT")
        self.assertEqual((c.r[0], c.r[1], c.c), (0xFF, 0x00, 0))

    def test_shifts_through_carry(self):
        c = run("LDI R0,0x81\nCLC\nSHL R0\nHLT")
        self.assertEqual((c.r[0], c.c), (0x02, 1))
        c = run("LDI R0,0x81\nCLC\nSHR R0\nHLT")
        self.assertEqual((c.r[0], c.c), (0x40, 1))

    def test_logic_and_flags(self):
        c = run("LDI R0,0xF0\nLDI R1,0x0F\nAND R0,R1\nHLT")
        self.assertEqual((c.r[0], c.z), (0, 1))
        c = run("LDI R0,0xF0\nLDI R1,0x0F\nXOR R0,R1\nHLT")
        self.assertEqual((c.r[0], c.z), (0xFF, 0))

    def test_cmp_keeps_register(self):
        c = run("LDI R0,3\nLDI R1,5\nCMP R0,R1\nHLT")
        self.assertEqual((c.r[0], c.c, c.z), (3, 1, 0))

    def test_load_store_and_loop(self):  # sum RAM[0..4] -> R2
        src = """
            LDI R0,0
            LDI R2,0
            LDI R3,5
            LDI R1,1
        loop:
            LD R1,[R0]
            ADD R2,R1
            LDI R1,1
            ADD R0,R1
            CMP R0,R3
            JNZ loop
            HLT
        """
        c = run(src, {i: v for i, v in enumerate([3, 9, 27, 81, 100])})
        self.assertEqual(c.r[2], (3 + 9 + 27 + 81 + 100) & 0xFF)

    def test_call_ret(self):
        c = run("LDI R0,1\nCALL f\nLDI R1,7\nHLT\nf:\nLDI R0,42\nRET")
        self.assertEqual((c.r[0], c.r[1]), (42, 7))


class RSA_Program(unittest.TestCase):
    def test_textbook_key(self):  # p=61, q=53: n=3233, e=17, d=2753
        n, e, d = 3233, 17, 2753
        for m in (0, 1, 2, 65, 72, 1234, 3232):
            c, _ = rsa(m, e, n)
            self.assertEqual(c, pow(m, e, n))
            back, _ = rsa(c, d, n)
            self.assertEqual(back, m, f"decrypt(encrypt({m}))")

    def test_random_keys(self):
        primes = [p for p in range(3, 182) if all(p % k for k in range(2, p))]
        rng = random.Random(5)
        for _ in range(25):
            p, q = rng.sample(primes, 2)
            n = p * q
            if n >= 32768:
                continue
            m, e = rng.randrange(n), rng.randrange(1, 65536)
            self.assertEqual(rsa(m, e, n)[0], pow(m, e, n), f"{m}^{e} mod {n}")

    def test_fits_and_cost(self):
        self.assertLessEqual(len(RSA), 256)
        _, cpu = rsa(65, 17, 3233)
        self.assertLess(cpu.cycles, 50_000)


if __name__ == "__main__":
    unittest.main()
