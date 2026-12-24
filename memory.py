"""Layer 3: memory. Still nothing but NAND gates underneath.

A gate's output depends only on its inputs right now. Memory needs a loop:
two gates feeding each other, so the pair keeps whatever state it was last
pushed into. Everything here is built on that loop.
"""

from __future__ import annotations

from gates import and_, mux, nand, nand_into, not_, ripple_adder
from transistor import Circuit


def d_latch(c: Circuit, d: str, en: str, q: str | None = None) -> str:
    """Transparent while en=1 (q follows d); holds its bit while en=0. 5 NANDs.

    The two NANDs on the right are the memory loop (an SR latch). The two on
    the left only let d through to it while en=1.
    """
    q = q or c.node("q")
    q_n = c.node("q_n")
    set_n = nand(c, d, en)
    reset_n = nand(c, not_(c, d), en)
    nand_into(c, set_n, q_n, q)
    nand_into(c, reset_n, q, q_n)
    return q


def dff(c: Circuit, d: str, clk: str, q: str | None = None) -> str:
    """Rising-edge D flip-flop: q takes d's value only when clk goes 0 -> 1.

    Master latch is open while clk=0 and follows d. On the rising edge it
    closes, freezing d, and the slave latch opens and shows the frozen value.
    Because the two latches are never open at the same time, a value can't
    race straight through: that's what makes shift registers and counters work.
    """
    master = d_latch(c, d, not_(c, clk))
    return d_latch(c, master, clk, q)


def register(c: Circuit, d: list[str], load: str, clk: str, qs: list[str] | None = None) -> list[str]:
    """N flip-flops that take new data on a clock edge only when load=1.

    Pass `qs` (wires made earlier with c.node) when the register's own output
    is needed to compute its input, like a CPU's registers feeding the ALU.
    """
    qs = qs or [c.node("reg_q") for _ in d]
    for di, qi in zip(d, qs):
        dff(c, mux(c, load, qi, di), clk, qi)  # load=0: feed q back to itself
    return qs


def counter(c: Circuit, width: int, clk: str, reset: str, zero: str, one: str) -> list[str]:
    """Counts up by 1 each clock edge; reset=1 clears it to 0 on the edge.

    The seed of the program counter: a register whose input is itself + 1.
    `zero` and `one` are wires tied to constant 0 and 1.
    """
    qs = [c.node("cnt_q") for _ in range(width)]
    plus_one, _ = ripple_adder(c, qs, [one] + [zero] * (width - 1), zero)
    keep = not_(c, reset)
    for s, qi in zip(plus_one, qs):
        dff(c, and_(c, s, keep), clk, qi)
    return qs


def tick(c: Circuit, clk: str = "clk") -> None:
    """One full clock cycle: rising edge, then back down."""
    c.set(**{clk: 1})
    c.settle()
    c.set(**{clk: 0})
    c.settle()
