# /app

```
SPEC.md                 the normative specification - read this first
depsolve/               the package you implement; `python3 -m depsolve` must work from /app
examples/
  instances/            16 worked registries
  expected/             their expected output, one file per registry
  proofs/               a complete accepted refutation of 13-diamond-conflict
  queries.json          38 worked semantics queries
  queries.expected.json their expected answers
public_tools/
  proof_structure_check.py   replay the resolution steps of a refutation
  gen_practice.py            synthesise practice registries at any scale
tests_public/
  run_public_tests.py   the visible half of the contract, run against examples/
```

## Working here

```bash
cd /app
python3 -m depsolve solve examples/instances/01-basic-resolve.json
python3 tests_public/run_public_tests.py            # the visible contract
python3 tests_public/run_public_tests.py 05 13      # only the examples you care about

python3 -m depsolve solve examples/instances/13-diamond-conflict.json \
  | python3 public_tools/proof_structure_check.py -

python3 public_tools/gen_practice.py --packages 1000 --seed 3 --out /tmp/big.json
time python3 -m depsolve solve /tmp/big.json > /dev/null
```

There is no network. Python 3.11 and its standard library are all you have, plus pytest, which the
verifier uses.

## What the graded verifier does that this does not

`tests_public` checks that your contract is right and that your semantics agree on 54 worked cases.
The verifier runs 100 checks on registries and queries synthesised at verification time from a seed
that is not in this image: exhaustive enumeration decides the small ones, every refutation is
replayed against its registry, twenty hand-built registries probe one specification rule each, and
twelve registries of 700 to 1500 packages are timed against a conforming implementation running on
the same machine. Section 10 of SPEC.md has the breakdown.
