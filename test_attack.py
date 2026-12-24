"""The SPA attack must recover the exponent from the power trace.

Run with:  python -m unittest -v
"""

import unittest
from pathlib import Path

from attack import attack_file

TRACES = Path(__file__).parent / "traces"


class SPA(unittest.TestCase):
    def test_all_traces_recovered(self):
        # leaky traces only; constant-time ones (rsa_ct_*) must NOT break
        files = [f for f in sorted(TRACES.glob("rsa_*.json")) if not f.name.startswith("rsa_ct_")]
        self.assertTrue(files, "no RSA traces; run run_rsa.py first")
        for f in files:
            with self.subTest(trace=f.name):
                r = attack_file(f)
                # success = recovered a WORKING key (the literal exponent, or an
                # equivalent one that decrypts identically -- just as total a break)
                self.assertTrue(r["match"], f"{f.name}: recovered {r['e']}")
                self.assertEqual(pow(r["m"], r["e"], r["n"]), r["ciphertext"])
                # and it beat brute force: the weight class is smaller than 2^16
                self.assertLess(r["weight_space"], 1 << 16)

    def test_small_exponent_recovered_exactly(self):
        f = TRACES / "rsa_65_17_3233.json"
        if f.exists():
            self.assertEqual(attack_file(f)["e"], 17)

    def test_constant_time_defeats_attack(self):
        """On a Montgomery-ladder trace the hump-counting attack must recover
        NO working key. (test_template_attack.py covers the attack that does.)"""
        cts = sorted(TRACES.glob("rsa_ct_*.json"))
        if not cts:
            self.skipTest("no constant-time traces yet")
        for f in cts:
            with self.subTest(trace=f.name):
                r = attack_file(f)
                self.assertFalse(r["match"], f"{f.name}: attack recovered {r['e']}")
                self.assertEqual(len(r["peaks"]), 32)  # the finder's cap, 2 per bit


if __name__ == "__main__":
    unittest.main()
