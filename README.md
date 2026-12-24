# My own logic gate and computer

"इससे नीचे कोई नहीं जा सकता" — हम जाएंगे.

A computer built from the transistor up, one layer at a time. Each layer may only
use the layer directly below it.

**[Play the write-up](https://kashaff-codes.github.io/transistor-computer/)**: read the chip's secret key
from its power use, then try the defended version.

## Run the tests

```powershell
python -m unittest -v
```

No packages to install: it only uses Python's standard library.

## Files

| File | What it is |
|------|------------|
| `transistor.py` | The simulator. Event-driven: only re-evaluates gates whose inputs changed. Has a power meter (`toggles`, and `settle()` returns how many nodes switched). |
| `reference_sim.py` | The original slow simulator, kept only as ground truth. |
| `gates.py` | NAND from transistors, everything else from NAND. |
| `test_gates.py` | Truth tables, adders, short circuits, the latch. |
| `memory.py` | Latch, flip-flop, register, counter, `tick()` for the clock. |
| `test_memory.py` | Latch hold, edge-only flip-flop, register load/hold, 6-stage shift register (no race-through), counter wrap + reset, counter vs reference sim. |
| `test_simulator.py` | Fast vs reference on 200 random circuits + latches, node for node. Power meter checks. |
| `bench.py` | Speed comparison (`python bench.py`). |
| `workbench/` | **nandscope**: `python workbench/build.py`, then open `workbench/index.html`. Schematic from the real netlist, waveforms + power trace recorded from the simulator, real test output. |
| `diagrams/` | `story.py` renders a phone-sized blueprint of the adder; `index.html` explains the layers. |

`writeup/` holds the illustrated write-up: `python writeup/build.py`, then open
`docs/index.html`.

## Speed (`python bench.py`)

A chip that's mostly idle memory, like a CPU, costs the same per step no matter how big the memory is:

| Chip | Transistors | Reference | Fast | Speedup |
|------|------------:|----------:|-----:|--------:|
| 8-bit adder + 256 latches | 2,336 | 6.3 ms | 0.13 ms | 50x |
| 8-bit adder + 2,048 latches | 16,672 | 47.2 ms | 0.13 ms | 369x |

## Layers

| # | Layer | File | Status |
|---|-------|------|--------|
| 0 | Transistors (switch-level CMOS: NMOS/PMOS, VDD, GND, shorts, floating nodes), event-driven, power meter | `transistor.py` | done |
| 1 | NAND from 4 transistors; every other gate from NAND only | `gates.py` | done |
| 2 | Half/full adder, ripple-carry adder | `gates.py` | done (4-bit tested on all 512 cases) |
| 3 | Memory: D latch (20 T) → rising-edge D flip-flop (44 T) → 8-bit register with load (480 T) → 8-bit counter (708 T) | `memory.py` | done |
| 4 | ALU: add/sub with carry, and/or/xor, shifts through carry, flags (1,848 T) | `alu.py` | done |
| 6 | CPU: our own instruction set (ISA), fetch → decode → execute | `ISA.md`, `emu.py`, `cpu.py` | done: 26,928 T, matches golden model every cycle (`test_cpu.py`) |
| 8b | **RSA on the transistor CPU** | `run_rsa.py` | done: 65^17 mod 3233 = 2790 = `pow()`, 12,000 cycles, ~2 min, power trace in `traces/` |
| 7 | Our own assembly language + assembler | `isa.py` | done |
| 8a | RSA in our assembly | `programs/rsa.asm` | done: 148 words, 65^17 mod 3233 in 11,982 cycles, matches `pow()` |

## Rules

- Only `nand_into()` in `gates.py` touches transistors. Everything else is NAND.
- No Python `and` / `or` / `not` / `^` to compute circuit bits. Python only
  wires things up and checks results in tests.
- Every layer gets exhaustive or near-exhaustive tests before the next one starts.

## Going even lower (later)

- Analog: simulate the NAND in LTspice with real transistor models, and see
  rise times and why the clock can't go infinitely fast.
- Physical: breadboard the NAND from 2N7000 / BS250 MOSFETs with LEDs.

## The power attack (works)

Square-and-multiply always squares, and multiplies again only when the key bit is
1. `template_attack.py` tells the two apart from the power alone and reads the key
bit by bit:

1. **Profile.** Record an identical chip with a known key (17) and learn what the
   power looks like around the start of a square and of a multiply.
2. **Attack.** Match those patterns along one recording of the victim.

It reads the exact RSA key 2753 and the exact Diffie-Hellman key 1013, neither used
for profiling. `test_template_attack.py` also checks that shuffled power gives no
key and that some added noise is survivable. Heavy noise defeats it.

**The first version was flawed.** `attack.py` counts "humps" to get the number of
1-bits, then tries keys of that weight. On shuffled power it still finds nearly as
many humps (14 to 16, against 18), so much of its count comes from the length of
the recording. It also miscounts the Diffie-Hellman run (23 of 24) and reaches a
working key only because the numbers are tiny. It stays here as the first attempt.

## The power defense (stops counting, not templates)

`programs/rsa_ct.asm` is the same RSA as a **Montgomery ladder**: one multiply and
one square per bit, whatever the bit is. The bit only controls a branchless XOR
swap. `test_defense.py` checks that the work is 32 multiplications for keys 1, 17,
2753 and 65535, so there is nothing left to count.

**It still leaks.** The swap mask is `0x00` for a 0 bit and `0xFF` for a 1 bit, and
those switch different numbers of transistors. Profiled with key 45213,
`template_attack.py` reads keys 1013 and 2753 exactly from one defended recording
each. (It also reads 17, but misplaces 5 of its 16 swaps, so that is weaker
evidence.) The usual next step is masking with random values. Not built yet.

## Diffie-Hellman (works)

Diffie-Hellman is `g^secret mod p`, the same modular exponentiation as RSA, so
`programs/rsa.asm` runs it unchanged and the template attack reads its key.

- `python run_dh.py` runs an exchange (p=2357, g=2). Alice's step runs on the
  transistor CPU: `A = 732`. Bob's side and the shared secret, `1127`, use Python.
- `test_dh.py` checks the exchange on the instruction-level model for four groups.

TOTP 2FA was the original idea, but SHA-1 does not fit in 256 instructions.

## Fault injection — a different class of attack (works)

Power analysis *listens*; fault injection *pokes*. A clock/voltage glitch at the
right instant makes a real CPU **skip an instruction**. `fault.py` models exactly
that and aims it at the exponent loop's back-branch, so the loop **aborts after
only the top k bits**. Both RSA programs leave the running value in `X`, so the
faulted output is `X_k = base^(top k bits) mod n`.

The attacker glitches the chip for k = 1, 2, 3, … and peels the exponent off the
**MSB down**: knowing the top (k−1) bits, the next bit b is whichever of {0,1}
makes `base^(2·prefix + b) mod n` equal the observed `X_k`. Only public base and
modulus are used.

- `python fault.py` → recovers the **exact** exponent (17), bit for bit — not an
  equivalent key.
- It breaks `programs/rsa_ct.asm`, the ladder, **just as easily**. Doing the same
  work for every key does nothing about a glitch. `fault.py` runs the attack on both
  and recovers 17 from each.
- `test_fault.py` proves exact recovery on four keys (incl. the DH private key),
  the break of the constant-time version, that `X_k` really is `base^(top k bits)`,
  and that a transient modulus bit-flip corrupts the result.

Lesson: **defense is per-attack.** The ladder answers counting, not faults, so a
separate countermeasure is needed (below).

## Fault defense — and defense in depth (works)

The glitch wins by reading `X` when the loop was cut short, so the fix is a
**branchless loop-completion check**: the loop exit — natural *or* glitched —
lands in `finish`, which checks `ECNT`. A full run leaves `ECNT == 0`; an aborted
run leaves `ECNT != 0`, and then the output is **zeroed** instead of released.
It's branchless on purpose — a plain `if` could be skipped by a second glitch, so
the check is folded into arithmetic (build a keep-mask from `ECNT`, `AND` it into
`X`). Skipping the loop branch lands you *in* the check, not past it.

- `programs/rsa_fault.asm` — the leaky RSA, hardened. `python fault.py` now reads
  `X_k = 0` for every early abort, so the attack dies at bit 1. Full runs still
  return the correct ciphertext.
- `programs/rsa_ct_fault.asm` — **layered defense**: the constant-time ladder
  *and* the fault check in one program. Every key
  runs 32 mulmods *and* a single glitch yields no partial result. The swap's power
  leak described above still applies.
- `test_fault.py` proves both stay correct, both defeat the loop-abort attack, every
  glitched partial is poisoned to 0 while the full run is intact, and the layered
  version keeps its key-independent mulmod count.

Honest limit: this stops the single-glitch loop-abort. A determined attacker who
can land a *second* precise glitch (to skip the check itself) needs a stronger
countermeasure — redundant computation with comparison — which doesn't fit the
256-instruction ROM in-line. The arms race is the point.

## The proof (works)

`proofs/` has a machine-checked proof that the ladder's constant-time swap is
correct for words of any width, with every gate built from NAND. It is written in
AnTT, the proof assistant from Anthropic's Rattle. `test_proof.py` checks that the
proved model matches `gates.py` and the real `cswap` routine.

It proves the swap's logic only, not timing, power, or the rest of RSA. See
[`proofs/README.md`](proofs/README.md) for the limits and how to check it.

## The goal

1. **Real crypto on the chip:** RSA and Diffie-Hellman (toy-size keys), both on
   the same `base^exp mod n` engine. (TOTP/HMAC-SHA1 was the original plan but
   doesn't fit a 256-instruction ROM — see the DH section.)
2. **Attack it through physics:** read the key from power (done,
   `template_attack.py`, defended version included); glitch it out (done,
   `fault.py`); then a hidden hardware trojan.
3. **Defend it:** the ladder (done, stops counting attacks only); the
   loop-completion fault check (done); masking against template attacks (open).

Order: fast simulator (done) → memory (done) → CPU designed around RSA's needs → RSA →
power analysis (done) → defense (done, later broken) → Diffie-Hellman (done) → fault injection (done)
→ fault defense (done) → hardware trojan.

## Whose work this is

The project and its direction are Kashaf Fatima's: building a computer from
transistors, putting RSA on it and attacking it through the hardware, making it
answer a real security problem, and using Rattle's proof assistant on only the
small part that mattered. Claude Code was the coding partner: it wrote the code and
proof as each step was worked through, proposed several of the attacks and
defenses, and caught the flaw in the first attack.
