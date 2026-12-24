"""Fault injection must (1) recover the EXACT exponent from either RSA program
via loop-abort glitching, (2) break the constant-time ladder just as easily as
the leaky version -- proving the power-analysis defense does nothing against
faults -- and (3) actually perturb the computation when a data bit is flipped.

All on the fast golden model; the fault is architectural, which is what a real
clock/voltage glitch causes.

Run with:  python -m unittest -v
"""

import unittest
from pathlib import Path

from emu import CPU
from fault import Device, FaultCPU, loop_abort_attack, program_for
from isa import assemble

HERE = Path(__file__).parent
LEAKY = (HERE / "programs" / "rsa.asm").read_text()
CONST = (HERE / "programs" / "rsa_ct.asm").read_text()
HARD = (HERE / "programs" / "rsa_fault.asm").read_text()          # hardened leaky
HARD_CT = (HERE / "programs" / "rsa_ct_fault.asm").read_text()    # layered defense

KEYS = [  # (base m, exponent e, modulus n) -- e is the secret
    (65, 17, 3233),
    (65, 2753, 3233),       # the RSA private exponent for this modulus
    (2, 1013, 2357),        # the Diffie-Hellman private key from run_dh.py
    (123, 45, 3233),
]


class FaultInjection(unittest.TestCase):
    def test_loop_abort_recovers_exact_key_leaky(self):
        for m, e, n in KEYS:
            with self.subTest(prog="rsa.asm", m=m, e=e, n=n):
                dev = Device(LEAKY, m, e, n, "eloop")
                got, _ = loop_abort_attack(dev)
                self.assertEqual(got, e, "fault attack must recover the exact exponent")

    def test_loop_abort_breaks_constant_time(self):
        """The money shot: the Montgomery ladder that defeated power analysis
        gives up the exact key to a glitch, exactly like the leaky version."""
        for m, e, n in KEYS:
            with self.subTest(prog="rsa_ct.asm", m=m, e=e, n=n):
                dev = Device(CONST, m, e, n, "loop")
                got, _ = loop_abort_attack(dev)
                self.assertEqual(got, e, "constant-time is NOT fault-resistant")

    def test_partial_outputs_are_prefix_powers(self):
        """X_k from the glitch really is base^(top k bits of e) mod n."""
        m, e, n = 65, 2753, 3233
        dev = Device(LEAKY, m, e, n, "eloop")
        for k in range(1, 17):
            top_k = e >> (16 - k)                 # the top k bits as an integer
            self.assertEqual(dev.faulted_output(k), pow(m, top_k, n), f"k={k}")

    def test_faulted_output_differs_from_correct(self):
        """A glitch that aborts early must actually change the output."""
        dev = Device(LEAKY, 65, 17, 3233, "eloop")
        self.assertEqual(dev.correct_output(), pow(65, 17, 3233))
        self.assertNotEqual(dev.faulted_output(8), dev.correct_output())

    def test_bit_flip_corrupts_result(self):
        """A transient bit-flip in the modulus mid-run corrupts the result --
        a different fault primitive (laser/voltage) from the loop-abort skip."""
        words, _ = program_for(LEAKY, 65, 17, 3233)
        correct = CPU(words).run()
        correct_x = correct.ram[6] | correct.ram[7] << 8
        # flip a bit of N (addr 0) partway through, after the preamble has written it
        faulted = FaultCPU(words, flip_cycle=400, flip_addr=0x00, flip_mask=0x08).run()
        faulted_x = faulted.ram[6] | faulted.ram[7] << 8
        self.assertNotEqual(faulted_x, correct_x)


class FaultDefense(unittest.TestCase):
    """The loop-completion check must keep RSA correct, poison every glitched
    partial, and so defeat the loop-abort attack -- on both the plain and the
    layered (constant-time) hardened programs."""

    HARDENED = [(HARD, "eloop", "rsa_fault.asm"), (HARD_CT, "loop", "rsa_ct_fault.asm")]

    def _run(self, words, m, e, n):
        ram = {0: n & 0xFF, 1: n >> 8, 2: e & 0xFF, 3: e >> 8, 4: m & 0xFF, 5: m >> 8}
        return CPU(words, ram).run()

    def test_hardened_still_computes_rsa(self):
        for text, _, name in self.HARDENED:
            words = assemble(text)
            for m, e, n in KEYS:
                with self.subTest(prog=name, m=m, e=e, n=n):
                    cpu = self._run(words, m, e, n)
                    self.assertEqual(cpu.ram[6] | cpu.ram[7] << 8, pow(m, e, n))

    def test_loop_abort_is_defeated(self):
        for text, label, name in self.HARDENED:
            for m, e, n in KEYS:
                with self.subTest(prog=name, m=m, e=e, n=n):
                    dev = Device(text, m, e, n, label)
                    with self.assertRaises(RuntimeError):      # no bit peels: X_k poisoned
                        loop_abort_attack(dev)

    def test_partials_poisoned_full_run_intact(self):
        for text, label, name in self.HARDENED:
            dev = Device(text, 65, 17, 3233, label)
            with self.subTest(prog=name):
                for k in range(1, 16):
                    self.assertEqual(dev.faulted_output(k), 0, f"k={k} not poisoned")
                self.assertEqual(dev.faulted_output(16), pow(65, 17, 3233))  # full run fine
                self.assertEqual(dev.correct_output(), pow(65, 17, 3233))

    def test_layered_keeps_power_resistance(self):
        """rsa_ct_fault must STILL be constant-time: identical mulmod (CALL) count
        for every key, so the power attack stays dead while faults are blocked."""
        words = assemble(HARD_CT)
        counts = set()
        for e in (1, 17, 255, 2753, 65535, 0xAAAA, 0xFFFF):
            counts.add(sum(1 for op in self._run(words, 65, e, 3233).trace if op == 14))
        self.assertEqual(len(counts), 1, f"mulmod count leaks the key: {counts}")


if __name__ == "__main__":
    unittest.main()
