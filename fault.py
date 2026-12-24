"""Fault injection on the transistor CPU's crypto -- a second, different class of
attack. Power analysis (template_attack.py) LISTENS; fault injection POKES.

The glitch. A clock or voltage glitch at the right instant makes a real CPU
*skip an instruction*. We model exactly that: skip one chosen instruction on one
chosen execution. Aim it at the exponent loop's back-branch (`JNZ eloop` /
`JNZ loop`) and the loop aborts early -- after processing only the top k bits of
the exponent. Both RSA programs leave the running value in X when they halt, so
the faulted output is:

        X_k = base ^ (top k bits of the exponent) mod n

The loop-abort attack. The attacker never sees the exponent. They glitch the
device for k = 1, 2, 3, ... and read X_k each time, recovering the exponent one
bit at a time from the MSB down: knowing the top (k-1) bits `prefix`, the k-th
bit b satisfies  X_k == base^(2*prefix + b) mod n, and only one of b in {0,1}
fits. Public base and n are all the arithmetic they need.

Two things worth noticing:
  * It recovers the EXACT exponent, bit for bit -- not an equivalent key.
  * It works IDENTICALLY on programs/rsa_ct.asm, the constant-time Montgomery
    ladder that defeats hump counting. Constant-time hides the amount of work
    but does nothing about a glitch. Defense is per-attack; see rsa_fault.asm.

Everything runs on the fast golden model (emu.CPU): the fault is architectural
(skip/flip), which is exactly what a physical glitch causes. No key material is
used by the attacker -- only the faulted outputs and the public base/modulus.

    python fault.py              # glitch 65^17 mod 3233 out of BOTH RSA versions
"""

from __future__ import annotations

from pathlib import Path

from emu import CPU
from isa import assemble

HERE = Path(__file__).parent
X_LO, X_HI = 0x06, 0x07          # both programs leave the result here


def symbols(text: str) -> dict[str, int]:
    """Label/.equ -> address, mirroring isa.assemble's pass 1 exactly."""
    lines, syms = [], {}
    for raw in text.splitlines():
        line = raw.split(";")[0].strip()
        while ":" in line:
            label, line = line.split(":", 1)
            syms[label.strip()] = len(lines)
            line = line.strip()
        if not line:
            continue
        if line.lower().startswith(".equ"):
            name, val = line[4:].split(",")
            syms[name.strip()] = int(val.strip(), 0)
            continue
        lines.append(line)
    return syms


def program_for(asm_text: str, m: int, e: int, n: int):
    """Assemble asm_text with a preamble that writes m, e, n into RAM (as run_rsa
    does). Returns (words, symbols) for the full image."""
    pre = []
    for addr, val in ((0, n & 0xFF), (1, n >> 8), (2, e & 0xFF), (3, e >> 8), (4, m & 0xFF), (5, m >> 8)):
        pre += [f"LDI R0,{val}", f"LDI R3,{addr}", "ST R0,[R3]"]
    full = "\n".join(pre) + "\n" + asm_text
    return assemble(full), symbols(full)


def back_branch_pc(words: list[int], target: int) -> int:
    """PC of the `JNZ target` instruction (op=BR=13, cond=JNZ -> rd=0, rs=2)."""
    for pc, w in enumerate(words):
        if (w >> 12) == 13 and (w >> 10) & 3 == 0 and (w >> 8) & 3 == 2 and (w & 0xFF) == target:
            return pc
    raise ValueError(f"no `JNZ {target}` branch found")


class FaultCPU(CPU):
    """Golden model plus one injected fault:
       * skip_pc / skip_nth : skip that instruction on its skip_nth execution
         (a glitched, un-executed instruction -> PC just advances).
       * flip_cycle / flip_addr / flip_mask : XOR a RAM byte at a given cycle
         (a laser/voltage bit-flip in data memory)."""

    def __init__(self, rom, ram=None, skip_pc=None, skip_nth=None,
                 flip_cycle=None, flip_addr=None, flip_mask=0):
        super().__init__(rom, ram)
        self.skip_pc, self.skip_nth, self.skip_hits = skip_pc, skip_nth, 0
        self.flip_cycle, self.flip_addr, self.flip_mask = flip_cycle, flip_addr, flip_mask

    def step(self) -> bool:
        if self.flip_cycle is not None and self.cycles == self.flip_cycle:
            self.ram[self.flip_addr] ^= self.flip_mask      # transient data fault
        if self.skip_pc is not None and self.pc == self.skip_pc:
            self.skip_hits += 1
            if self.skip_hits == self.skip_nth:             # glitch: skip this instruction
                self.trace.append(self.rom[self.pc] >> 12)
                self.cycles += 1
                npc = (self.pc + 1) & 0xFF
                halted = npc == self.pc
                self.pc = npc
                return not halted
        return super().step()


class Device:
    """The victim: a chip running RSA/DH with a SECRET exponent baked in. The
    attacker may call faulted_output(k); they never read the exponent."""

    def __init__(self, asm_text: str, m: int, e: int, n: int, loop_label: str):
        self.words, syms = program_for(asm_text, m, e, n)
        self.branch_pc = back_branch_pc(self.words, syms[loop_label])
        self.m, self.n, self._secret = m, n, e

    def correct_output(self) -> int:
        cpu = CPU(self.words).run()
        return cpu.ram[X_LO] | cpu.ram[X_HI] << 8

    def faulted_output(self, k: int) -> int:
        """Glitch the loop to abort after k iterations; return X_k."""
        cpu = FaultCPU(self.words, skip_pc=self.branch_pc, skip_nth=k).run()
        return cpu.ram[X_LO] | cpu.ram[X_HI] << 8


def loop_abort_attack(device: Device, bits: int = 16):
    """Recover the exact exponent from faulted partial outputs. Uses only the
    public base (device.m) and modulus (device.n)."""
    m, n = device.m, device.n
    e = 0
    trace = []
    for k in range(1, bits + 1):
        xk = device.faulted_output(k)
        for b in (0, 1):
            if pow(m, (e << 1) | b, n) == xk:
                e = (e << 1) | b
                break
        else:
            raise RuntimeError(
                f"bit {k}: X_k={xk} fits neither base^(2*prefix) nor base^(2*prefix+1) -- "
                f"partial output unusable (poisoned by a fault check, or base has tiny order)")
        trace.append((k, xk, e))
    return e, trace


if __name__ == "__main__":
    m, e, n = 65, 17, 3233

    print("=" * 70)
    print("ATTACK: loop-abort glitch vs the undefended programs")
    print("=" * 70)
    for asm, label, name in (("rsa.asm", "eloop", "leaky square-and-multiply"),
                             ("rsa_ct.asm", "loop", "CONSTANT-TIME ladder")):
        dev = Device((HERE / "programs" / asm).read_text(), m, e, n, label)
        got, tr = loop_abort_attack(dev)
        print(f"\n{asm}  --  {name}")
        print(f"  correct output (full run) : {dev.correct_output()}  (= pow = {pow(m, e, n)})")
        print(f"  glitching loop-abort k=1..16, reading X_k = base^(top k bits):")
        for k, xk, partial in tr[:6]:
            print(f"    k={k:>2}: X_k={xk:>4}  -> bits so far = {partial:0{k}b}")
        print(f"    ...")
        print(f"  recovered exponent = {got}   secret was {e}   "
              f"{'EXACT KEY RECOVERED' if got == e else 'FAILED'}")

    print("\n" + "=" * 70)
    print("DEFENSE: the same glitch vs the fault-hardened programs")
    print("=" * 70)
    for asm, label, name in (("rsa_fault.asm", "eloop", "hardened square-and-multiply"),
                             ("rsa_ct_fault.asm", "loop", "LAYERED: ladder + fault check")):
        dev = Device((HERE / "programs" / asm).read_text(), m, e, n, label)
        print(f"\n{asm}  --  {name}")
        print(f"  correct output (full run) : {dev.correct_output()}  (= pow = {pow(m, e, n)})")
        print(f"  glitched X_8 = {dev.faulted_output(8)}  (0 = poisoned: loop-completion check fired)")
        try:
            got, _ = loop_abort_attack(dev)
            print(f"  recovered exponent = {got}   *** DEFENSE FAILED ***")
        except RuntimeError as ex:
            print(f"  attack DEFEATED -- no usable partial leaks ({ex})")
