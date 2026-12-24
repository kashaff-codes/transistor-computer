"""Run RSA on the transistor CPU, check it against pow(), save the power trace.

    python run_rsa.py                 # 65^17 mod 3233
    python run_rsa.py M E N

The inputs are written into RAM by a short preamble of LDI/ST instructions
(the program "initialises its data"), then rsa.asm runs.
Output: traces/rsa_M_E_N.json with the per-cycle power trace and opcodes.
"""

import json
import sys
import time
from pathlib import Path

from cpu import HardwareCPU
from emu import CPU
from isa import assemble

HERE = Path(__file__).parent


ASM = "rsa.asm"  # overridden by --ct


def program_for(m, e, n):
    pre = []
    for addr, val in ((0, n & 0xFF), (1, n >> 8), (2, e & 0xFF), (3, e >> 8), (4, m & 0xFF), (5, m >> 8)):
        pre += [f"LDI R0,{val}", f"LDI R3,{addr}", "ST R0,[R3]"]
    return assemble("\n".join(pre) + "\n" + (HERE / "programs" / ASM).read_text())


def run(m, e, n, quiet=False, ram_bits=4):
    prog = program_for(m, e, n)
    ref = CPU(prog).run()
    t0 = time.perf_counter()
    hw = HardwareCPU(prog, ram_bits=ram_bits)
    built = time.perf_counter() - t0
    hw.reset()
    while hw.step():
        if not quiet and hw.cycles % 1000 == 0:
            print(f"  cycle {hw.cycles:>6,}/{ref.cycles:,}  ({time.perf_counter() - t0:.0f}s)", flush=True)
    s = hw.state()
    result = s["ram"][6] | s["ram"][7] << 8
    out = {"m": m, "e": e, "n": n, "result": result, "expected": pow(m, e, n),
           "cycles": hw.cycles, "transistors": len(hw.c.transistors),
           "seconds": round(time.perf_counter() - t0, 1), "build_seconds": round(built, 1),
           "power": hw.power, "opcodes": ref.trace}
    assert hw.cycles == ref.cycles, (hw.cycles, ref.cycles)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--ct"]
    tag = ""
    ram_bits = 4
    if "--ct" in sys.argv:
        ASM, tag, ram_bits = "rsa_ct.asm", "ct_", 5   # ladder needs >16 RAM bytes
    m, e, n = (int(x) for x in args[:3]) if len(args) >= 3 else (65, 17, 3233)
    r = run(m, e, n, ram_bits=ram_bits)
    (HERE / "traces").mkdir(exist_ok=True)
    path = HERE / "traces" / f"rsa_{tag}{m}_{e}_{n}.json"
    path.write_text(json.dumps(r))
    ok = r["result"] == r["expected"]
    print(f"{m}^{e} mod {n} = {r['result']} (pow says {r['expected']}) {'OK' if ok else 'WRONG'}")
    print(f"{r['transistors']:,} transistors, {r['cycles']:,} cycles, {r['seconds']}s -> {path.name}")
    sys.exit(0 if ok else 1)
