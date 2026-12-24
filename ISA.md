# The instruction set

An 8-bit CPU designed backwards from one goal: **run RSA**.

## The machine

| Thing | Size |
|---|---|
| Registers | 4 × 8 bits: `R0 R1 R2 R3` |
| Flags | `C` (carry / borrow), `Z` (zero) |
| Program memory (ROM) | 256 instructions × 16 bits, separate from data ("Harvard") |
| Data memory (RAM) | up to 256 bytes, addressed by a register |
| Program counter `PC` | 8 bits |
| Link register `LR` | 8 bits, holds one return address |

Every instruction is one 16-bit word and takes one clock cycle.

## Encoding

```
 15    12 11 10  9  8  7             0
+--------+-----+-----+---------------+
| opcode |  rd |  rs |  imm8 / addr  |
+--------+-----+-----+---------------+
```

## Instructions

| Op | Assembly | Does | Flags |
|---|---|---|---|
| 0 | `LDI rd, imm` | rd = imm | — |
| 1 | `LD rd, [rs]` | rd = RAM[rs] | — |
| 2 | `ST rd, [rs]` | RAM[rs] = rd | — |
| 3 | `MOV rd, rs` | rd = rs | — |
| 4 | `ADD rd, rs` | rd = rd + rs | C = carry out, Z |
| 5 | `ADC rd, rs` | rd = rd + rs + C | C = carry out, Z |
| 6 | `SUB rd, rs` | rd = rd − rs | C = borrow, Z |
| 7 | `SBC rd, rs` | rd = rd − rs − C | C = borrow, Z |
| 8 | `AND rd, rs` | rd = rd & rs | Z |
| 9 | `OR rd, rs` | rd = rd \| rs | Z |
| A | `XOR rd, rs` | rd = rd ^ rs | Z |
| B | `SHL rd` / `SHR rd` | shift through carry: SHL: C←bit7, rd = rd<<1 \| oldC. SHR: C←bit0, rd = rd>>1 \| oldC<<7. (rs field: 0 = left, 1 = right) | C, Z |
| C | `CMP rd, rs` | like SUB, result thrown away | C = borrow (rd < rs), Z (rd = rs) |
| D | `BR cond, addr` | if cond: PC = addr. cond in rd:rs = 0 always (`JMP`), 1 `JZ`, 2 `JNZ`, 3 `JC`, 4 `JNC` | — |
| E | `CALL addr` | LR = PC + 1, PC = addr | — |
| F | `RET` | PC = LR | — |

Pseudo-instructions: `HLT` = jump to itself (the machine stops when PC doesn't
change). `CLC` = `CMP R0, R0` (clears C, sets Z).

Flags only change on ALU instructions. `LDI`, `LD`, `ST`, `MOV`, branches, `CALL`
and `RET` leave them alone, so a carry survives while you load the next bytes.
That is the whole trick behind multi-byte arithmetic.

## Why these instructions (designed for RSA)

RSA encryption is `c = m^e mod n`. With toy keys (n < 32768) the numbers are
16 bits, on an 8-bit machine, so:

- **`ADC` / `SBC`**: add and subtract numbers bigger than one byte, a byte at a
  time, passing the carry along.
- **`SHL` / `SHR` through carry**: shift 16-bit numbers one bit (doubling, and
  reading the exponent's bits one at a time).
- **`CMP` + `JC`**: "is r ≥ n?" for the mod step.
- **`LD` / `ST` through a register**: walk through numbers stored in memory.
- **`CALL` / `RET`**: the multiply-mod routine is called up to 32 times. There's
  one link register and no stack, so calls can't nest (RSA doesn't need them to).

No multiply or divide instruction: `programs/rsa.asm` builds modular
multiplication out of shifts, adds and compares. That makes RSA slow, which
is exactly what makes the power-analysis attack later possible: the work the
chip does depends on the secret key's bits.

## Golden model

`emu.py` runs this spec in plain Python. It's the reference that the
transistor-level CPU will be checked against, instruction for instruction.
(Python's own arithmetic is allowed there: it's a test oracle, not the chip.)
