"""Layer 0: a switch-level transistor simulator (event-driven).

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

Speed: the circuit is split once into "channel-connected components" (CCCs):
the sets of nodes that transistor channels can ever join, with VDD and GND
cutting the groups apart. In CMOS one CCC is basically one gate. When a node
changes, only the CCCs whose transistors it switches are re-evaluated, so a
settle costs time in proportion to what actually changed, not to the size of
the chip.

Timing: every re-evaluation reads the values from before the step and writes
after it (a "unit delay" per step), exactly like the reference simulator in
reference_sim.py, which tests check this against.

Power meter: `toggles` counts every time any node changes value. Real CMOS
burns energy mostly when nodes switch, so this is our power trace.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import count

Z = "Z"  # floating
X = "X"  # short circuit / unknown

VDD = "VDD"
GND = "GND"
RAILS = frozenset((VDD, GND))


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


class Circuit:
    def __init__(self) -> None:
        self.transistors: list[Transistor] = []
        self.values: dict[str, object] = {VDD: 1, GND: 0}
        self.inputs: set[str] = set()
        self.toggles = 0  # power meter: total node value changes so far
        self.steps = 0  # total unit-delay steps so far
        self._ids = count()
        self._dirty = True  # structure changed: rebuild CCCs on next settle
        self._pending: set[str] = set()  # inputs changed since last settle
        # Filled in by _build():
        self._cccs: list[tuple[tuple[str, ...], tuple[Transistor, ...]]] = []
        self._ccc_of: dict[str, int] = {}
        self._gate_fanout: dict[str, tuple[int, ...]] = {}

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
        self._dirty = True

    def input(self, name: str) -> str:
        self.inputs.add(name)
        self.values.setdefault(name, 0)
        self._dirty = True
        return name

    # ----- running --------------------------------------------------------
    def set(self, **bits: int) -> None:
        for name, bit in bits.items():
            if name not in self.inputs:
                raise KeyError(f"{name!r} is not an input")
            if bit not in (0, 1):
                raise ValueError(f"{name}={bit!r}: inputs must be 0 or 1")
            if self.values[name] != bit:
                self.values[name] = bit
                self.toggles += 1
                self._pending.add(name)

    def get(self, name: str):
        return self.values[name]

    def settle(self, max_steps: int = 1000, on_step=None) -> int:
        """Run until stable. Returns how many nodes toggled while settling.

        on_step, if given, is called after every unit-delay step with the dict
        of nodes that just changed: that's how waveforms and power traces are
        recorded.
        """
        if self._dirty:
            self._build()
            scheduled = set(range(len(self._cccs)))
        else:
            scheduled = set()
            for n in self._pending:
                scheduled.update(self._gate_fanout.get(n, ()))
                if n in self._ccc_of:
                    scheduled.add(self._ccc_of[n])
        self._pending.clear()

        before = self.toggles
        values = self.values
        for _ in range(max_steps):
            if not scheduled:
                return self.toggles - before
            changed: dict[str, object] = {}
            for cid in scheduled:
                self._eval(cid, changed)
            scheduled = set()
            for n, v in changed.items():
                values[n] = v
                scheduled.update(self._gate_fanout.get(n, ()))
            self.toggles += len(changed)
            self.steps += 1
            if on_step is not None:
                on_step(changed)
        if scheduled:
            raise Oscillation(f"circuit did not settle in {max_steps} steps")
        return self.toggles - before

    # ----- internals ------------------------------------------------------
    def _build(self) -> None:
        parent: dict[str, str] = {}

        def find(n: str) -> str:
            parent.setdefault(n, n)
            while parent[n] != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n

        for t in self.transistors:
            ends = [n for n in (t.a, t.b) if n not in RAILS]
            for n in ends:
                find(n)
            if len(ends) == 2:
                parent[find(ends[0])] = find(ends[1])

        members: dict[str, list[str]] = {}
        for n in parent:
            members.setdefault(find(n), []).append(n)
        roots = list(members)
        index = {r: i for i, r in enumerate(roots)}

        trans: list[list[Transistor]] = [[] for _ in roots]
        for t in self.transistors:
            end = t.a if t.a not in RAILS else t.b
            if end in RAILS:
                continue  # rail-to-rail transistor: nothing to evaluate
            trans[index[find(end)]].append(t)

        self._cccs = [(tuple(members[r]), tuple(trans[i])) for i, r in enumerate(roots)]
        self._ccc_of = {n: index[find(n)] for n in parent}
        fanout: dict[str, set[int]] = {}
        for i, (_, ts) in enumerate(self._cccs):
            for t in ts:
                fanout.setdefault(t.gate, set()).add(i)
        self._gate_fanout = {n: tuple(s) for n, s in fanout.items()}
        self._dirty = False

    def _eval(self, cid: int, changed: dict[str, object]) -> None:
        nodes, transistors = self._cccs[cid]
        values = self.values
        parent = {n: n for n in nodes}
        parent[VDD] = VDD
        parent[GND] = GND

        def find(n: str) -> str:
            while parent[n] != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n

        for t in transistors:
            if t.conducts(values[t.gate]):
                parent[find(t.a)] = find(t.b)

        groups: dict[str, list[str]] = {}
        for n in nodes:
            groups.setdefault(find(n), []).append(n)
        vdd_root, gnd_root = find(VDD), find(GND)
        inputs = self.inputs

        for root, group in groups.items():
            driven = {values[n] for n in group if n in inputs}
            if root == vdd_root:
                driven.add(1)
            if root == gnd_root:
                driven.add(0)
            if len(driven) == 1:
                value = next(iter(driven))
            elif driven:
                value = X
            else:
                held = {values[n] for n in group}
                value = held.pop() if len(held) == 1 else Z
            for n in group:
                if n not in inputs and values[n] != value:
                    changed[n] = value
