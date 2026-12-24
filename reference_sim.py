"""REFERENCE simulator: the original, slow, obviously-correct version.

It recomputes every transistor on every step. Kept only so tests can check
that the fast simulator in transistor.py gives identical answers.

Layer 0: a switch-level transistor simulator.

Nothing above this file is allowed to use Python's `and`, `or`, `not` or `^`
to compute logic. Every bit is decided by transistors conducting or not.

Model (switch-level CMOS):
  * A node holds 0, 1, Z (floating: nothing drives it) or X (short: driven
    to 0 and 1 at once).
  * An NMOS transistor connects its two channel terminals when its gate is 1.
  * A PMOS transistor connects them when its gate is 0.
  * VDD is always 1, GND is always 0, and input nodes are whatever you set.
  * Nodes joined by conducting transistors share a value. A group that reaches
    VDD only is 1, GND only is 0, both is X (a short circuit), neither keeps
    the charge it had before (that is how real dynamic memory works), or Z.

`settle()` repeats this until nothing changes, like a real circuit settling
after its inputs flip.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import count

Z = "Z"  # floating
X = "X"  # short circuit / unknown

VDD = "VDD"
GND = "GND"


class Oscillation(RuntimeError):
    """The circuit never settled (e.g. a ring oscillator)."""


@dataclass(frozen=True)
class Transistor:
    kind: str  # "nmos" or "pmos"
    gate: str
    a: str
    b: str

    def conducts(self, gate_value) -> bool:
        if self.kind == "nmos":
            return gate_value == 1
        return gate_value == 0


class ReferenceCircuit:
    def __init__(self) -> None:
        self.transistors: list[Transistor] = []
        self.values: dict[str, object] = {VDD: 1, GND: 0}
        self.inputs: set[str] = set()
        self._ids = count()

    # ----- building -------------------------------------------------------
    def node(self, prefix: str = "n") -> str:
        """A fresh, uniquely named internal node."""
        name = f"{prefix}#{next(self._ids)}"
        self.values.setdefault(name, Z)
        return name

    def nmos(self, gate: str, a: str, b: str) -> None:
        self._add(Transistor("nmos", gate, a, b))

    def pmos(self, gate: str, a: str, b: str) -> None:
        self._add(Transistor("pmos", gate, a, b))

    def _add(self, t: Transistor) -> None:
        for n in (t.gate, t.a, t.b):
            self.values.setdefault(n, Z)
        self.transistors.append(t)

    def input(self, name: str) -> str:
        self.inputs.add(name)
        self.values.setdefault(name, 0)
        return name

    # ----- running --------------------------------------------------------
    def set(self, **bits: int) -> None:
        for name, bit in bits.items():
            if name not in self.inputs:
                raise KeyError(f"{name!r} is not an input")
            if bit not in (0, 1):
                raise ValueError(f"{name}={bit!r}: inputs must be 0 or 1")
            self.values[name] = bit

    def get(self, name: str):
        return self.values[name]

    def settle(self, max_steps: int = 1000) -> None:
        for _ in range(max_steps):
            new = self._step()
            if new == self.values:
                return
            self.values = new
        raise Oscillation(f"circuit did not settle in {max_steps} steps")

    def _step(self) -> dict[str, object]:
        # Union-find over nodes joined by a conducting channel.
        parent = {n: n for n in self.values}

        def find(n: str) -> str:
            while parent[n] != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n

        for t in self.transistors:
            if t.conducts(self.values[t.gate]):
                parent[find(t.a)] = find(t.b)

        groups: dict[str, list[str]] = {}
        for n in self.values:
            groups.setdefault(find(n), []).append(n)

        drivers = {VDD, GND} | self.inputs
        new: dict[str, object] = {}
        for members in groups.values():
            driven = {self.values[n] for n in members if n in drivers}
            if driven == {0} or driven == {1}:
                value = driven.pop()
            elif driven:
                value = X
            else:
                # Not driven: keep the stored charge if the group agrees on it.
                held = {self.values[n] for n in members}
                value = held.pop() if len(held) == 1 else Z
            for n in members:
                new[n] = self.values[n] if n in drivers else value
        return new
