# Proof: the constant-time swap is correct

`src/Lib.antt` proves the swap used by `programs/rsa_ct.asm` and
`programs/rsa_ct_fault.asm`, in AnTT, the proof assistant that ships with
Anthropic's Rattle.

For words of **any** width, with the XOR and AND built only from NAND:

| Theorem | Says |
|---|---|
| `swap_on_x`, `swap_on_y` | mask all ones: the two values trade places |
| `swap_off_x`, `swap_off_y` | mask all zeros: both values are unchanged |

AnTT's main kernel and its second kernel both accept it, with no axioms.

## What it does not prove

- **Timing or power.** The swap does leak through power: `template_attack.py`
  reads the key from it.
- **The rest of RSA.** `mulmod` and the ladder are tested, not proved.
- **The chip itself.** The proof is about a model. `test_proof.py` ties the model
  to the project: same NAND table as the transistors, same wiring as `gates.py`,
  and the real `cswap` routine run on every byte pair with both masks (on the
  emulator).

This is a proof in AnTT, not a program verified by the Rattle compiler. AnTT is
a research preview with known holes, so don't rely on it for production.

## Check it

This uses the `antt-build` container, which has AnTT built from
`anthropics/rattle` commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`.
Run from the project folder:

```powershell
docker start antt-build
docker cp proofs/. antt-build:/work/chip
docker exec -w /work/chip antt-build /work/rattle/antt/target/release/antt check --no-cache src
docker stop antt-build
```

Success is `18 declaration(s) admitted, 0 rejected`.
