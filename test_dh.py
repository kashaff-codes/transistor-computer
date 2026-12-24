"""Diffie-Hellman on the chip: (1) the exchange must actually agree on a shared
secret, and (2) the SAME SPA attack must lift Alice's private key out of her
power trace -- because DH is the identical leaky square-and-multiply as RSA.

Correctness runs on the fast golden model (emu.CPU) with the SAME program RSA
uses (programs/rsa.asm is a generic base^exp mod n engine). The attack half
reads the trace run_dh.py saved from the transistor CPU.

Run with:  python -m unittest -v
"""

import unittest
from pathlib import Path

from attack import attack_file
from emu import CPU
from isa import assemble

HERE = Path(__file__).parent
ENGINE = assemble((HERE / "programs" / "rsa.asm").read_text())  # base^exp mod n
TRACES = HERE / "traces"


def modexp(base, exp, mod):
    """base^exp mod mod on the golden model, via the shared RSA/DH engine."""
    ram = {0: mod & 0xFF, 1: mod >> 8, 2: exp & 0xFF, 3: exp >> 8, 4: base & 0xFF, 5: base >> 8}
    cpu = CPU(ENGINE, ram).run()
    return cpu.ram[6] | cpu.ram[7] << 8


class DiffieHellman(unittest.TestCase):
    GROUPS = [  # (prime p, generator g, Alice secret a, Bob secret b)
        (2357, 2, 1013, 773),     # Handbook of Applied Cryptography example group
        (2357, 2, 5, 2048),       # low-weight and high-bit secrets
        (23, 5, 6, 15),           # tiny textbook group
        (3851, 2, 1234, 2345),    # a bigger modulus
    ]

    def test_exchange_agrees(self):
        """The chip must reach the same shared secret from both sides."""
        for p, g, a, b in self.GROUPS:
            with self.subTest(p=p, g=g):
                A = modexp(g, a, p)
                B = modexp(g, b, p)
                self.assertEqual(A, pow(g, a, p))
                self.assertEqual(B, pow(g, b, p))
                s_alice = modexp(B, a, p)       # B^a
                s_bob = modexp(A, b, p)          # A^b
                self.assertEqual(s_alice, s_bob, "both sides must agree")
                self.assertEqual(s_alice, pow(g, a * b, p), "shared != g^(ab)")

    def test_attack_recovers_private_key(self):
        """Alice's power trace must give up her private exponent -- same attack
        as RSA, no changes, because it's the same leak."""
        f = TRACES / "dh_2_1013_2357.json"
        if not f.exists():
            self.skipTest("no DH trace yet; run `python run_dh.py` first")
        r = attack_file(f)
        self.assertTrue(r["match"], f"attack failed to recover a working key: {r['e']}")
        # the recovered exponent reproduces Alice's public key A = g^a mod p
        self.assertEqual(pow(r["m"], r["e"], r["n"]), r["ciphertext"])
        # and it beat brute force
        self.assertLess(r["weight_space"], 1 << 16)

    def test_attack_result_is_usable_private_key(self):
        """Recovered key (literal a or an equivalent) must derive the real shared
        secret -- proving the break is total, not cosmetic."""
        f = TRACES / "dh_2_1013_2357.json"
        if not f.exists():
            self.skipTest("no DH trace yet; run `python run_dh.py` first")
        import json
        d = json.loads(f.read_text())
        p, g = d["n"], d["m"]
        b = 773                                  # Bob's secret (from run_dh.py defaults)
        B = pow(g, b, p)
        true_shared = pow(B, d["e"], p)          # using Alice's real secret
        a_hat = attack_file(f)["e"]              # what the attacker recovered
        self.assertEqual(pow(B, a_hat, p), true_shared, "recovered key gives wrong shared secret")


if __name__ == "__main__":
    unittest.main()
