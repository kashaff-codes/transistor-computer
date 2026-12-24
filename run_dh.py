"""Diffie-Hellman key exchange on the transistor CPU -- and the SAME power
attack lifting a private key out of it.

The punchline: Diffie-Hellman is g^secret mod p, which is the IDENTICAL modular
exponentiation our RSA already does. programs/rsa.asm is a generic
`base^exp mod n` engine, so the chip runs DH with no new silicon and no new
program -- we just hand it DH's numbers. And because it is the same leaky
square-and-multiply, template_attack.py (profiled on RSA) recovers the secret exponent
here too. For RSA that exponent was the private key d; for DH it is Alice's
private key a. Same chip, same leak, same attack, two protocols.

The exchange (toy group so the 16-bit machine can hold it):
    public:  prime p, generator g
    Alice:   secret a, publishes A = g^a mod p
    Bob:     secret b, publishes B = g^b mod p
    shared:  s = B^a mod p = A^b mod p
The attacker sees only p, g and the public A, reads Alice's power trace,
recovers a, and then computes the shared secret s themselves. Total break.

    python run_dh.py              # textbook group p=2357, g=2
    python run_dh.py P G A B      # custom prime/generator/secrets
Output: traces/dh_<g>_<a>_<p>.json -- Alice's public-key power trace, in the
exact format attack.py consumes (so the attack doesn't know it isn't RSA).
"""

import json
import sys
from pathlib import Path

from run_rsa import run

HERE = Path(__file__).parent


def exchange(p, g, a, b, quiet=True):
    """Run the DH exchange and return (trace_of_Alice_public_key, A, B, shared).

    Only Alice's public-key step A = g^a mod p runs on the transistor chip --
    that is the operation whose power we attack (secret exponent a drives the
    square-and-multiply). The chip run is slow, so Bob's endpoint and the
    shared-secret check use the oracle; every one of them is the identical
    base^exp mod n the chip just did, so nothing is being hidden. The exchange's
    correctness on the chip's own engine is proven separately in test_dh.py."""
    # Alice's public key A = g^a mod p -- ON THE CHIP. base=g, exp=a (SECRET), n=p.
    alice = run(g, a, p, quiet=quiet)
    A = alice["result"]
    assert A == pow(g, a, p), (A, pow(g, a, p))

    B = pow(g, b, p)                      # Bob's public key (his own machine)
    shared = pow(B, a, p)                 # shared secret, both sides must agree
    assert shared == pow(A, b, p), "DH identity g^(ab) broke"

    return alice, A, B, shared


if __name__ == "__main__":
    args = [int(x) for x in sys.argv[1:5]]
    p, g, a, b = args if len(args) >= 4 else (2357, 2, 1013, 773)

    alice, A, B, shared = exchange(p, g, a, b, quiet=False)

    (HERE / "traces").mkdir(exist_ok=True)
    path = HERE / "traces" / f"dh_{g}_{a}_{p}.json"
    path.write_text(json.dumps(alice))

    print(f"Diffie-Hellman on the chip:  p={p}  g={g}")
    print(f"  Alice secret a={a}  ->  public A = g^a mod p = {A}")
    print(f"  Bob   secret b={b}  ->  public B = g^b mod p = {B}")
    print(f"  shared secret s = B^a mod p = A^b mod p = {shared}  (both sides agree)")
    print(f"  Alice's public-key power trace -> {path.name}  ({alice['cycles']:,} cycles)")
    print(f"\nNow:  python template_attack.py   (reads a from the saved p=2357 recording)")
