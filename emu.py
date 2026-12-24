"""Golden model: runs the ISA in ISA.md exactly. The hardware CPU is checked against this."""

from __future__ import annotations


class CPU:
    def __init__(self, rom: list[int], ram: dict[int, int] | None = None):
        self.rom = rom + [0] * (256 - len(rom))
        self.ram = bytearray(256)
        for a, v in (ram or {}).items():
            self.ram[a] = v
        self.r = [0, 0, 0, 0]
        self.c = self.z = 0
        self.pc = self.lr = 0
        self.cycles = 0
        self.trace: list[int] = []  # opcode executed each cycle (for the attacks later)

    def step(self) -> bool:
        """Run one instruction. Returns False once halted."""
        w = self.rom[self.pc]
        op, rd, rs, imm = w >> 12, (w >> 10) & 3, (w >> 8) & 3, w & 0xFF
        r, npc = self.r, (self.pc + 1) & 0xFF
        if op == 0:
            r[rd] = imm
        elif op == 1:
            r[rd] = self.ram[r[rs]]
        elif op == 2:
            self.ram[r[rs]] = r[rd]
        elif op == 3:
            r[rd] = r[rs]
        elif op in (4, 5):
            s = r[rd] + r[rs] + (self.c if op == 5 else 0)
            r[rd], self.c = s & 0xFF, s >> 8
            self.z = int(r[rd] == 0)
        elif op in (6, 7, 12):
            d = r[rd] - r[rs] - (self.c if op == 7 else 0)
            self.c, self.z = int(d < 0), int(d & 0xFF == 0)
            if op != 12:
                r[rd] = d & 0xFF
        elif op in (8, 9, 10):
            r[rd] = (r[rd] & r[rs], r[rd] | r[rs], r[rd] ^ r[rs])[op - 8]
            self.z = int(r[rd] == 0)
        elif op == 11:
            if rs & 1:
                out, r[rd] = r[rd] & 1, (r[rd] >> 1) | (self.c << 7)
            else:
                out, r[rd] = r[rd] >> 7, ((r[rd] << 1) | self.c) & 0xFF
            self.c, self.z = out, int(r[rd] == 0)
        elif op == 13:
            cond = (rd << 2) | rs
            if (cond == 0 or (cond == 1 and self.z) or (cond == 2 and not self.z)
                    or (cond == 3 and self.c) or (cond == 4 and not self.c)):
                npc = imm
        elif op == 14:
            self.lr, npc = npc, imm
        else:
            npc = self.lr
        self.trace.append(op)
        self.cycles += 1
        halted = npc == self.pc
        self.pc = npc
        return not halted

    def run(self, max_cycles: int = 1_000_000) -> "CPU":
        while self.step():
            if self.cycles >= max_cycles:
                raise RuntimeError("did not halt")
        return self
