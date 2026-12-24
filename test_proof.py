"""Does the model proved in proofs/src/Lib.antt match the real chip?

AnTT proves the theorems (see proofs/README.md). A proof is only about its
model, so these tests tie that model to the project:
  * its NAND table equals the 4-transistor NAND,
  * its XOR and AND have the same NAND wiring as gates.py,
  * the real `cswap` in both constant-time programs does what the theorems say,
    for every pair of bytes and both masks.

Run with:  python -m unittest -v test_proof
"""

import re
import unittest
from pathlib import Path
from unittest import mock

import gates
from emu import CPU
from isa import assemble
from transistor import Circuit

HERE = Path(__file__).parent
MODEL = (HERE / "proofs" / "src" / "Lib.antt").read_text(encoding="utf-8")


def model_wiring(name):
    """The right side of `name a b = ...` in the AnTT file, as nested tuples."""
    body = re.search(rf"^{name} a b = (.+)$", MODEL, re.M).group(1)
    tokens = re.findall(r"[()]|\w+", body)

    def atom():
        token = tokens.pop(0)
        if token != "(":
            return token
        value = call()
        assert tokens.pop(0) == ")"
        return value

    def call():
        assert tokens.pop(0) == "nand"
        return ("nand", atom(), atom())

    value = call()
    assert not tokens
    return value


def chip_wiring(gate):
    """Build a gate from gates.py, recording its NANDs instead of making them."""
    with mock.patch.object(gates, "nand", lambda c, a, b: ("nand", a, b)):
        return gate(None, "a", "b")


def cswap_program(asm):
    """Only the real cswap routine from an .asm file, called once."""
    text = (HERE / "programs" / asm).read_text(encoding="utf-8")
    equs = "\n".join(re.findall(r"^\.equ.*$", text, re.M))
    routine = re.search(r"^cswap:.*?^\s+RET\b", text, re.M | re.S).group(0)
    return assemble(f"{equs}\nCALL cswap\nHLT\n{routine}")


class ModelMatchesChip(unittest.TestCase):
    def test_nand_table_matches_transistors(self):
        rows = re.findall(r"^nand (true|false) (true|false) = (true|false)$", MODEL, re.M)
        self.assertEqual(len(set(rows)), 4)
        for row in rows:
            a, b, want = (int(v == "true") for v in row)
            c = Circuit()
            out = gates.nand(c, c.input("a"), c.input("b"))
            c.set(a=a, b=b)
            c.settle()
            self.assertEqual(c.get(out), want, row)

    def test_wiring_matches_gates_py(self):
        self.assertEqual(model_wiring("xor"), chip_wiring(gates.xor))
        self.assertEqual(model_wiring("and"), chip_wiring(gates.and_))

    def check_cswap(self, asm):
        prog = cswap_program(asm)
        T0L, T0H, T1L, T1H, MASK = range(0x10, 0x15)
        for mask in (0x00, 0xFF):
            for x in range(256):
                for y in range(256):
                    ram = CPU(prog, {T0L: x, T0H: y, T1L: y, T1H: x, MASK: mask}).run().ram
                    got = (ram[T0L], ram[T0H], ram[T1L], ram[T1H])
                    want = (y, x, x, y) if mask else (x, y, y, x)
                    if got != want:
                        self.fail(f"{asm}: mask={mask:#x} x={x} y={y}: {got} != {want}")

    def test_cswap_every_byte_pair(self):
        self.check_cswap("rsa_ct.asm")

    def test_cswap_every_byte_pair_fault_hardened(self):
        self.check_cswap("rsa_ct_fault.asm")


if __name__ == "__main__":
    unittest.main()
