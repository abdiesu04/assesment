# Odyssey task: deterministic dependency resolver

An Odyssey submission in the **Library clone** family. The agent implements `depsolve`, a
dependency resolver whose answer is pinned by a written preference order rather than by search
order, and which must emit a machine-checkable resolution refutation when a registry has no
solution.

* `SUBMISSION.md` - the text for every field of the draft form, plus the resource and network
  settings to enter.
* `dist/deterministic-dependency-resolver-nested.zip` - **the bundle to upload**. Inspection wants
  the required paths inside a single task directory, the way the authoring guide's tree shows them;
  an archive with them at the root was rejected with "required file missing" on 17 Aug 2026.
  `dist/deterministic-dependency-resolver-flat.zip` is that root-level layout, kept only as a
  fallback.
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

`./trial.sh` runs the real thing end to end from the packed archive: unpack, build
`environment/Dockerfile`, then a nop run and an oracle run in containers with networking disabled,
the resources `task.toml` declares, and `tests/` and `solution/` mounted read only. It asserts the
nop floors at 0/100 with a non-zero exit and the oracle reaches 100/100 with exit 0. It uses
`podman` (no daemon needed); `sudo apt-get install -y podman` is enough.

Without a container runtime you can still exercise the verifier by pointing `ODYSSEY_APP_DIR` at a
directory laid out like `/app`.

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

| implementation | score | where it loses |
| --- | --- | --- |
| reference (oracle) | **100/100** | nothing; 103-115s of verifier time on four seeds |
| untouched skeleton (nop) | 0/100 | every channel at its floor |
| returns any valid solution, not the canonical one | 77/100 | performance 0/12, medium 14/20, small 12/15 |
| right lexicographic loop, wrong name order | 73/100 | performance 0/12, medium 11/20 |
| correct verdicts, stub refutation | 61/100 | unsat_proofs 0/20, small 7/15 |
| prerelease gate removed | 58/100 | five channels; was 90/100 before the gate traps |
| always claims unsatisfiable, fabricated proof | 0/100 | everything |

The bar is 80, so every measured near-miss fails. The gate-removed row is why the generated
registries plant an unfinished version just above each package's newest release: no constraint can
name it, so it changes no correct answer, and an implementation that matches prereleases by
precedence alone selects it.

Beyond the harness, the reference agrees with the independent exhaustive enumerator on 32,000
generated registries and on all 20 hand-built registries and 75 hand-written query expectations.
Over 40 samples of the timed family the reference needs a median of 4.1s, a p90 of 9.2s and a
maximum of 18.3s; instances past 14s are discarded during corpus construction rather than graded.
