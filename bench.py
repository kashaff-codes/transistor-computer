"""Speed check: fast simulator vs reference, on N-bit ripple adders.

Run with:  python bench.py
"""

import random
import time

import gates
from reference_sim import ReferenceCircuit
from transistor import Circuit


def adder(cls, width):
    c = cls()
    a = [c.input(f"a{k}") for k in range(width)]
    b = [c.input(f"b{k}") for k in range(width)]
    gates.ripple_adder(c, a, b, c.input("cin"))
    c.settle()
    return c


def time_additions(c, width, n, rng):
    start = time.perf_counter()
    for _ in range(n):
        bits = {f"a{k}": rng.randint(0, 1) for k in range(width)}
        bits |= {f"b{k}": rng.randint(0, 1) for k in range(width)}
        c.set(cin=0, **bits)
        c.settle()
    return (time.perf_counter() - start) / n


def chip_with_memory(cls, n_latches):
    """An 8-bit adder next to n idle latches: like a CPU, where most of the
    chip (the memory) holds still while a small part computes."""
    c = adder(cls, 8)
    for k in range(n_latches):
        s_n, r_n = c.input(f"s{k}"), c.input(f"r{k}")
        c.set(**{s_n: 1, r_n: 1})
        q, q_n = c.node("q"), c.node("q_n")
        for out, x, fb in ((q, s_n, q_n), (q_n, r_n, q)):
            mid = c.node()
            c.pmos(x, "VDD", out)
            c.pmos(fb, "VDD", out)
            c.nmos(x, out, mid)
            c.nmos(fb, mid, "GND")
    c.settle()
    return c


if __name__ == "__main__":
    print("Mostly-idle chip (8-bit adder working, memory latches holding):")
    print(f"{'latches':>8} {'transistors':>12} {'reference':>12} {'fast':>12} {'speedup':>8}")
    for n in (256, 2048):
        fast = chip_with_memory(Circuit, n)
        ref = chip_with_memory(ReferenceCircuit, n)
        t_ref = time_additions(ref, 8, 5, random.Random(0))
        t_fast = time_additions(fast, 8, 50, random.Random(0))
        print(f"{n:>8} {len(fast.transistors):>12,} "
              f"{t_ref * 1000:>10.1f}ms {t_fast * 1000:>10.2f}ms {t_ref / t_fast:>7.0f}x")

    print("\nAdders alone (everything switches, so less to skip):")
    print(f"{'adder':>8} {'transistors':>12} {'reference':>12} {'fast':>12} {'speedup':>8}")
    for width in (8, 32, 128):
        fast = adder(Circuit, width)
        ref = adder(ReferenceCircuit, width)
        n_ref = 20 if width <= 32 else 3
        t_ref = time_additions(ref, width, n_ref, random.Random(0))
        t_fast = time_additions(fast, width, 50, random.Random(0))
        print(f"{width:>6}-bit {len(fast.transistors):>12,} "
              f"{t_ref * 1000:>10.1f}ms {t_fast * 1000:>10.2f}ms {t_ref / t_fast:>7.0f}x")
