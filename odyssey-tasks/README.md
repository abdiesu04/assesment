# Odyssey task: deterministic dependency resolver

An Odyssey submission in the **Library clone** family. The agent implements `depsolve`, a
dependency resolver whose answer is pinned by a written preference order rather than by search
order, and which must emit a machine-checkable resolution refutation when a registry has no
solution.

* `SUBMISSION.md` - the text for every field of the draft form, plus the resource and network
  settings to enter.
* `dist/deterministic-dependency-resolver.zip` - the bundle to upload.
* `./build_bundle.sh` - regenerate and repack. Run it after any edit.

## Layout

```
spec_body.md              the normative specification, single source
instruction_head.md       problem framing; prepended to make instruction.md
spec_head.md              header; prepended to make environment/SPEC.md
build_bundle.sh           assemble both documents, refresh the sealed reference copy, check the
                          required paths and task.toml, zip

deterministic-dependency-resolver/
  task.toml               [metadata] [agent] [verifier] [environment]
  instruction.md          generated: instruction_head.md + spec_body.md
  environment/
    Dockerfile            python:3.11-slim; COPY . /app
    SPEC.md               generated: spec_head.md + spec_body.md
    depsolve/             the skeleton the agent finds; both commands unimplemented
    examples/             16 worked registries and 38 worked queries with expected answers
    public_tools/         refutation structure checker, practice registry generator
    tests_public/         the visible contract, 59 checks
  tests/                  sealed verifier
    test.sh               entrypoint; 100 pytest cases, exits 0 at 80 or above
    grade.py              corpus synthesis and the seven graded channels
    test_odyssey.py       one pytest case per check
    graderlib/
      generate.py         seeded registry and query synthesis
      corpus.py           20 hand-built registries, 75 hand-written query expectations
      bruteforce.py       exhaustive canonical resolver; independent ground truth
      proofcheck.py       replays refutations against the registry
      runner.py           subprocess plumbing
      refdepsolve/        sealed copy of the reference implementation
  solution/
    solve.sh              installs the reference into /app and smoke tests it
    reference/depsolve/   the authored reference implementation
```

## Reproducing the validation

No Docker is needed to exercise the verifier: point `ODYSSEY_APP_DIR` at a directory laid out like
`/app`.

```bash
# oracle: expect 100/100
cp -r deterministic-dependency-resolver/environment /tmp/app-oracle
ODYSSEY_APP_DIR=/tmp/app-oracle bash deterministic-dependency-resolver/solution/solve.sh
(cd deterministic-dependency-resolver && ODYSSEY_APP_DIR=/tmp/app-oracle bash tests/test.sh)

# nop: expect 0/100
cp -r deterministic-dependency-resolver/environment /tmp/app-nop
(cd deterministic-dependency-resolver && ODYSSEY_APP_DIR=/tmp/app-nop bash tests/test.sh)
```

`ODYSSEY_SEED` fixes the corpus for a reproducible run; without it the seed comes from the clock and
`os.urandom`, and is printed and recorded in `odyssey_report.json`.

## Measured results

| implementation | score | notes |
| --- | --- | --- |
| reference (oracle) | 100/100 | 103s and 111s of verifier time on two seeds |
| untouched skeleton (nop) | 0/100 | every channel at its floor |
| returns any valid solution | 77/100 | loses every timed registry and half the medium ones |
| right loop, wrong name order | 70/100 | |
| correct verdicts, stub proof | 66/100 | the whole proof channel plus unsatisfiable instances |
| always claims unsatisfiable | 0/100 | |
| prerelease gate removed | see `SUBMISSION.md` | 90/100 before gate traps were added, below the bar after |

Beyond the harness, the reference agrees with the independent exhaustive enumerator on 32,000
generated registries and on all 20 hand-built registries and 75 hand-written query expectations.
