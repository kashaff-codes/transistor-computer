"""Layer 6: the whole CPU, in transistors. Implements ISA.md.

Single-cycle Harvard design: every rising clock edge executes one instruction.

    PC ──► ROM ──► decoder ──► control wires
            │                     │
            ▼                     ▼
          imm8      R[rd], R[rs] ──► ALU ──► write-back mux ──► registers, flags
                         │
                         └──► RAM (address = R[rs])

The program is baked into the ROM as wiring (a "mask ROM"): one AND gate per
word picks it out of the PC decoder, and each output bit is an OR of the words
that have a 1 there. RAM is 16 bytes in hardware (addresses wrap at 16), which
is all rsa.asm uses.
"""

from __future__ import annotations

from alu import alu, or_tree
from gates import and_, mux, not_, or_, ripple_adder
from memory import dff, register
from transistor import Circuit


def and_tree(c, xs):
    while len(xs) > 1:
        xs = [and_(c, xs[i], xs[i + 1]) if i + 1 < len(xs) else xs[i] for i in range(0, len(xs), 2)]
    return xs[0]


def decoder(c, bits):
    """n wires -> 2^n wires, exactly one of them 1."""
    lits = [(not_(c, b), b) for b in bits]
    return [and_tree(c, [lits[j][(k >> j) & 1] for j in range(len(bits))]) for k in range(1 << len(bits))]


def muxn(c, sel, ins):
    level = ins
    for s in sel:
        level = [mux(c, s, level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def bus_value(c, wires):
    v = 0
    for k, w in enumerate(wires):
        b = c.get(w)
        if b not in (0, 1):
            return None
        v |= b << k
    return v


class HardwareCPU:
    def __init__(self, program: list[int], ram_bits: int = 4):
        self.c = c = Circuit()
        clk, rst = c.input("clk"), c.input("rst")
        zero, one = c.input("zero"), c.input("one")
        c.set(one=1)

        def wires(name, n):
            return [c.node(name) for _ in range(n)]

        # state: made first, because the logic below reads it
        self.R = [wires(f"r{k}", 8) for k in range(4)]
        self.C, self.Z = c.node("flagC"), c.node("flagZ")
        self.PC, self.LR = wires("pc", 8), wires("lr", 8)
        self.RAM = [wires(f"ram{a}", 8) for a in range(1 << ram_bits)]

        # ROM
        lo, hi = decoder(c, self.PC[:4]), decoder(c, self.PC[4:])
        ones = [[] for _ in range(16)]
        for k, w in enumerate(program):
            if w:
                hit = and_(c, lo[k & 15], hi[k >> 4])
                for j in range(16):
                    if (w >> j) & 1:
                        ones[j].append(hit)
        ins = [or_tree(c, hs) if hs else zero for hs in ones]
        imm, rs, rd = ins[0:8], ins[8:10], ins[10:12]

        # decode
        (LDI, LD, ST, MOV, ADD, ADC, SUB, SBC,
         AND, OR, XOR, SH, CMP, BR, CALL, RET) = decoder(c, ins[12:16])

        def any_(*xs):
            return or_tree(c, list(xs))

        # read registers and RAM
        RA = [muxn(c, rd, [self.R[k][i] for k in range(4)]) for i in range(8)]
        RB = [muxn(c, rs, [self.R[k][i] for k in range(4)]) for i in range(8)]
        addr = RB[:ram_bits]
        ram_out = [muxn(c, addr, [cell[i] for cell in self.RAM]) for i in range(8)]

        # ALU
        sel = [any_(AND, XOR, and_(c, SH, rs[0])), any_(OR, XOR, MOV), any_(SH, MOV)]
        y, cout, zf = alu(c, RA, RB, self.C, sel, any_(SUB, SBC, CMP), any_(ADC, SBC))

        # write-back
        wdata = [mux(c, LDI, mux(c, LD, y[i], ram_out[i]), imm[i]) for i in range(8)]
        reg_write = any_(LDI, LD, MOV, ADD, ADC, SUB, SBC, AND, OR, XOR, SH)
        for k, sel_k in enumerate(decoder(c, rd)):
            register(c, wdata, and_(c, reg_write, sel_k), clk, self.R[k])
        register(c, [cout, zf], any_(ADD, ADC, SUB, SBC, AND, OR, XOR, SH, CMP), clk, [self.C, self.Z])
        for a, sel_a in enumerate(decoder(c, addr)):
            register(c, RA, and_(c, ST, sel_a), clk, self.RAM[a])

        # next PC
        cond = decoder(c, [rs[0], rs[1], rd[0]])
        ok = any_(cond[0], and_(c, cond[1], self.Z), and_(c, cond[2], not_(c, self.Z)),
                  and_(c, cond[3], self.C), and_(c, cond[4], not_(c, self.C)))
        jump = or_(c, and_(c, BR, ok), CALL)
        pc1, _ = ripple_adder(c, self.PC, [one] + [zero] * 7, zero)
        live = not_(c, rst)
        for i in range(8):
            nxt = mux(c, RET, mux(c, jump, pc1[i], imm[i]), self.LR[i])
            dff(c, and_(c, nxt, live), clk, self.PC[i])
        register(c, pc1, CALL, clk, self.LR)

        self.power: list[int] = []  # node toggles per clock cycle
        self.cycles = 0
        c.settle()

    def tick(self) -> int:
        c = self.c
        c.set(clk=1)
        p = c.settle()
        c.set(clk=0)
        p += c.settle()
        return p

    def reset(self):
        self.c.set(rst=1)
        self.c.settle()
        self.tick()
        self.c.set(rst=0)
        self.c.settle()

    def step(self) -> bool:
        """One instruction. Returns False once halted (PC didn't move)."""
        before = self.pc
        self.power.append(self.tick())
        self.cycles += 1
        return self.pc != before

    def run(self, max_cycles: int = 1_000_000):
        self.reset()
        while self.step():
            if self.cycles >= max_cycles:
                raise RuntimeError("did not halt")
        return self

    @property
    def pc(self):
        return bus_value(self.c, self.PC)

    def state(self):
        g = self.c.get
        return {"r": [bus_value(self.c, r) for r in self.R], "c": g(self.C), "z": g(self.Z),
                "pc": self.pc, "ram": [bus_value(self.c, m) for m in self.RAM]}
