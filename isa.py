"""Assembler for the ISA in ISA.md.  assemble(text) -> list of 16-bit words."""

from __future__ import annotations

import re

OPS = {"LDI": 0, "LD": 1, "ST": 2, "MOV": 3, "ADD": 4, "ADC": 5, "SUB": 6, "SBC": 7,
       "AND": 8, "OR": 9, "XOR": 10, "SH": 11, "CMP": 12, "BR": 13, "CALL": 14, "RET": 15}
CONDS = {"JMP": 0, "JZ": 1, "JNZ": 2, "JC": 3, "JNC": 4}
RRR = {"MOV", "ADD", "ADC", "SUB", "SBC", "AND", "OR", "XOR", "CMP"}


def word(op, rd=0, rs=0, imm=0):
    return (op << 12) | (rd << 10) | (rs << 8) | (imm & 0xFF)


def reg(tok):
    m = re.fullmatch(r"\[?R([0-3])\]?", tok.strip().upper())
    if not m:
        raise SyntaxError(f"bad register {tok!r}")
    return int(m.group(1))


def assemble(text: str) -> list[int]:
    lines, syms = [], {}
    for raw in text.splitlines():  # pass 1: labels and .equ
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

    def num(tok):
        tok = tok.strip()
        return syms[tok] if tok in syms else int(tok, 0)

    words = []
    for pc, line in enumerate(lines):  # pass 2
        mn, _, rest = line.partition(" ")
        mn = mn.upper()
        args = [a.strip() for a in rest.split(",")] if rest.strip() else []
        if mn == "LDI":
            words.append(word(0, reg(args[0]), 0, num(args[1])))
        elif mn in ("LD", "ST"):
            words.append(word(OPS[mn], reg(args[0]), reg(args[1])))
        elif mn in RRR:
            words.append(word(OPS[mn], reg(args[0]), reg(args[1])))
        elif mn in ("SHL", "SHR"):
            words.append(word(11, reg(args[0]), int(mn == "SHR")))
        elif mn in CONDS:
            cond = CONDS[mn]
            words.append(word(13, cond >> 2, cond & 3, num(args[0])))
        elif mn == "CALL":
            words.append(word(14, imm=num(args[0])))
        elif mn == "RET":
            words.append(word(15))
        elif mn == "HLT":
            words.append(word(13, 0, 0, pc))
        elif mn == "CLC":
            words.append(word(12, 0, 0))
        else:
            raise SyntaxError(f"line {pc}: unknown instruction {mn!r}")
    if len(words) > 256:
        raise ValueError(f"program is {len(words)} words; ROM holds 256")
    return words
