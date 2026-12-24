"""The transistor CPU vs the golden model, compared after every single cycle.

Run with:  python -m unittest -v
"""

import random
import unittest

from cpu import HardwareCPU
from emu import CPU
from isa import assemble


def lockstep(tc, src, max_cycles=5000):
    prog = assemble(src)
    hw, ref = HardwareCPU(prog), CPU(prog)
    hw.reset()
    for cycle in range(max_cycles):
        running = ref.step()
        hw_running = hw.step()
        s = hw.state()
        where = f"cycle {cycle}, pc {ref.pc}"
        tc.assertEqual(s["pc"], ref.pc, where)
        for k in range(4):
            if s["r"][k] is not None:
                tc.assertEqual(s["r"][k], ref.r[k], f"R{k} at {where}")
        for name, v in (("c", ref.c), ("z", ref.z)):
            if s[name] in (0, 1):
                tc.assertEqual(s[name], v, f"flag {name} at {where}")
        for a, v in enumerate(s["ram"]):
            if v is not None:
                tc.assertEqual(v, ref.ram[a], f"RAM[{a}] at {where}")
        tc.assertEqual(hw_running, running, where)
        if not running:
            tc.assertNotIn(None, s["r"], "registers left undefined")
            return hw, ref
    tc.fail("did not halt")


def random_program(rng, n=40):
    lines = ["LDI R0,%d" % rng.randrange(256), "LDI R1,%d" % rng.randrange(256),
             "LDI R2,%d" % rng.randrange(256), "LDI R3,%d" % rng.randrange(256), "CLC"]
    labels = 0
    for i in range(n):
        r = lambda: f"R{rng.randrange(4)}"
        kind = rng.random()
        if kind < 0.45:
            op = rng.choice(["ADD", "ADC", "SUB", "SBC", "AND", "OR", "XOR", "CMP", "MOV"])
            lines.append(f"{op} {r()},{r()}")
        elif kind < 0.55:
            lines.append(f"{rng.choice(['SHL', 'SHR'])} {r()}")
        elif kind < 0.65:
            lines.append(f"LDI {r()},{rng.randrange(256)}")
        elif kind < 0.8:  # memory, address kept < 16
            lines.append(f"LDI R3,{rng.randrange(16)}")
            lines.append(f"{rng.choice(['LD', 'ST'])} R{rng.randrange(3)},[R3]")
        else:  # forward conditional branch, so it always terminates
            labels += 1
            lines.append(f"{rng.choice(['JZ', 'JNZ', 'JC', 'JNC'])} L{labels}")
            lines.append(f"{rng.choice(['ADD', 'XOR', 'SUB'])} {r()},{r()}")
            lines.append(f"L{labels}:")
    # make every RAM cell read so far defined is irrelevant: the checker skips undefined cells
    lines.append("HLT")
    return "\n".join(lines)


class CPU_vs_GoldenModel(unittest.TestCase):
    def test_loop_with_memory(self):
        lockstep(self, """
            LDI R0,0
            LDI R1,10
        fill:               ; RAM[i] = i*3 for i < 10
            MOV R2,R0
            ADD R2,R0
            ADD R2,R0
            ST R2,[R0]
            LDI R3,1
            ADD R0,R3
            CMP R0,R1
            JNZ fill
            LDI R0,0
            LDI R2,0
        sum:
            LD R3,[R0]
            ADD R2,R3
            LDI R3,1
            ADD R0,R3
            CMP R0,R1
            JNZ sum
            HLT
        """)

    def test_call_ret_and_shifts(self):
        lockstep(self, """
            LDI R0,0x81
            LDI R1,0
            LDI R2,0
            LDI R3,0
            CALL rot
            CALL rot
            HLT
        rot:
            CLC
            SHL R0
            ADC R1,R2
            SHR R0
            RET
        """)

    def test_random_programs(self):
        rng = random.Random(2026)
        for trial in range(15):
            with self.subTest(trial=trial):
                lockstep(self, random_program(rng))


if __name__ == "__main__":
    unittest.main()
