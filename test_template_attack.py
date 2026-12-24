"""Run with:  python -m unittest -v test_template_attack"""

import random
import unittest

from template_attack import (CALL, attack, attack_ladder, key_from, load, profile, profile_ladder,
                             steps, swap_starts)

VICTIMS = ("rsa_2790_2753_3233.json", "dh_2_1013_2357.json")


class TemplateAttack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates, cls.first = profile(load("rsa_65_17_3233.json"))

    def read(self, power):
        return attack(power, self.templates, self.first)

    def test_reads_exact_keys_from_power_alone(self):
        for name in VICTIMS:
            with self.subTest(name):
                rec = load(name)
                r = self.read(rec["power"])          # only the power is passed in
                self.assertEqual(r["e"], rec["e"])
                self.assertEqual(r["steps"], steps(rec["e"]))
                # every start is at the exact cycle, checked against the real log
                self.assertEqual(r["starts"], [i for i, op in enumerate(rec["opcodes"]) if op == CALL])

    def test_shuffled_power_gives_nothing(self):
        """The control: same numbers, same length, no signal, so no key."""
        rng = random.Random(2)
        for name in VICTIMS:
            rec = load(name)
            for _ in range(3):
                p = rec["power"][:]
                rng.shuffle(p)
                self.assertNotEqual(self.read(p)["e"], rec["e"])

    def test_survives_some_noise(self):
        rng = random.Random(2)
        for name in VICTIMS:
            rec = load(name)
            p = [x + rng.gauss(0, 200) for x in rec["power"]]
            self.assertEqual(self.read(p)["e"], rec["e"])

    def test_steps_round_trip(self):
        for e in (1, 17, 1013, 2753, 65535):
            self.assertEqual(key_from(steps(e)), e)


class LadderAttack(unittest.TestCase):
    """The constant-time ladder stops counting attacks, not this one."""

    @classmethod
    def setUpClass(cls):
        cls.templates, cls.first = profile_ladder(load("rsa_ct_65_45213_3233.json"))

    def test_reads_exact_keys_from_defended_chip(self):
        for e in (1013, 2753):
            with self.subTest(e=e):
                rec = load(f"rsa_ct_65_{e}_3233.json")
                r = attack_ladder(rec["power"], self.templates, self.first)
                self.assertEqual(r["e"], e)
                self.assertEqual(r["starts"], swap_starts(rec))

    def test_shuffled_power_gives_nothing(self):
        rng = random.Random(2)
        for e in (1013, 2753):
            p = load(f"rsa_ct_65_{e}_3233.json")["power"]
            rng.shuffle(p)
            self.assertNotEqual(attack_ladder(p, self.templates, self.first)["e"], e)


if __name__ == "__main__":
    unittest.main()
