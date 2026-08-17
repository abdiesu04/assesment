# Odyssey submission - deterministic dependency resolver

Copy each block below into the matching field of the draft form, then upload
`dist/deterministic-dependency-resolver-nested.zip` through the signed upload URL. That archive
wraps the task in a single directory; inspection rejected the otherwise identical archive that
placed the required paths at the root.

Rebuild the bundle with `./build_bundle.sh` after any edit: it regenerates
`instruction.md` and `environment/SPEC.md` from `spec_body.md`, refreshes the grader's sealed copy
of the reference implementation, re-checks the required paths and `task.toml`, and rezips.

---

## Task identity

**Title**

```
Deterministic dependency resolver with machine-checked unsatisfiability proofs
```

**Working slug**

```
deterministic-dependency-resolver
```

**Collection family**

```
Library clone
```

**Task family**

```
feature_development
```

**Verifier family**

```
programmatic
```

---

## Objective

```
Implement `depsolve`, a dependency resolver, in /app. It is graded through two commands:
`python3 -m depsolve solve INSTANCE` and `python3 -m depsolve match QUERIES`. Python 3.11 with
the standard library only; there is no network at any point. /app ships a skeleton with the CLI
surface declared and both commands unimplemented, the full normative specification at
/app/SPEC.md, sixteen worked registries and thirty-eight worked semantics queries with their
expected answers in /app/examples, a runnable visible test suite, a refutation structure checker,
and a practice-instance generator.

The resolver has to get three things right, and each is graded separately.

1. Version and constraint semantics. A strict MAJOR.MINOR.PATCH[-PRERELEASE] grammar with
   semver-2.0.0 precedence and no build metadata, and a constraint language of unions of
   intersections of comparators (>=, >, <=, <, =, ^, ~, *, ',' for and, '||' for or) with the
   caret and tilde expansions specified exactly. Matching carries a prerelease gate: a candidate
   with a prerelease is only matched by an intersection in which some comparator names a
   prerelease sharing the candidate's major.minor.patch triple. So `*` never matches a
   prerelease, `>=1.0.0` does not match `2.0.0-rc.1`, and `<2.0.0` does not match `2.0.0-rc.1`
   either even though it is smaller by precedence - while `^2.0.0-rc.1` does match `2.0.0-rc.2`.

2. Canonical resolution. A registry usually admits many valid solutions, and exactly one is
   accepted. A solution maps package names to versions such that every root dependency and every
   dependency of every selected version is satisfied, and the mapping is exactly the root's
   closure - not a superset of it. Extend a solution to every package name with the value ABSENT,
   order values by preference (ABSENT first, then descending version), and compare two solutions
   by walking package names in ascending byte order to the first name where they differ. That
   total order has a unique greatest element, and `solve` must return it. The rule reads as "keep
   the footprint small, prefer new versions, break ties by name", and its consequences are the
   trap: with `root -> yarrow-cli ^1.0.0`, where 1.0.0 needs nothing and 1.1.0 needs
   `bright-extra`, the answer is the *older* `yarrow-cli@1.0.0` alone, because omitting a package
   that sorts earlier beats every version of it. "Newest version of each root dependency" is a
   wrong implementation of this specification, not a paraphrase of it.

3. Refutations. When no solution exists, `solve` must print `"status": "unsatisfiable"` together
   with a resolution proof over literals `+name@version` / `-name@version`. Leaves are axioms that
   cite a registry fact - a root dependency, one version's dependency, or the uniqueness of two
   versions of one package - and the verifier recomputes each cited clause from the registry using
   the specified matching rules rather than trusting what the proof declares. Internal steps are
   single resolutions on a pivot literal, recomputed from their parents. The proof is accepted only
   when the step named as the conclusion carries the empty clause. A bare `unsatisfiable` verdict
   scores nothing.

Definition of done: `python3 -m depsolve solve` returns the canonical solution for satisfiable
registries and an accepted refutation for unsatisfiable ones, `python3 -m depsolve match` answers
the six semantics query kinds exactly, both honour the exit-code and byte-clean-stdout contract of
SPEC.md section 8, the answer is deterministic across runs, and registries of roughly 700 to 1500
packages are resolved within max(8s, 4x) where x is a conforming implementation's time on the same
machine in the same run.
```

---

## Motivation

```
This is the resolver a package manager runs to turn a registry snapshot plus a set of root
requirements into a lockfile, and it is written the way an infrastructure team would specify it
after being burned twice.

The first burn is irreproducibility. Real resolvers return whichever valid solution their search
order happens to reach first, so two versions of the same tool, or the same tool on two machines,
can produce different lockfiles from identical inputs - and the diff is unreviewable because
nothing says which answer was correct. Pinning the answer to a written preference order instead of
to an implementation's search order is what makes a lockfile diffable, cacheable and auditable,
and it is a real requirement: it is why resolution algorithms get specified rather than described.

The second burn is "could not resolve dependencies", the error every developer has seen and nobody
can act on. A resolver that emits a checkable derivation of its failure can tell the user which
requirement chains collided; a resolver that just reports failure cannot, and neither can anyone
debugging it. Requiring the proof to be machine-checked against the registry is also what makes
the negative half of the task gradable at all, which is the same reason production systems that
must justify a refusal - build systems, package managers, policy engines, SMT-backed configuration
tools - carry proof or explanation machinery rather than a boolean.

Both requirements are ordinary engineering asks that turn out to demand real machinery: a version
set algebra with exact edge-case semantics, a search that propagates constraints and learns from
its dead ends, an outer optimisation loop that turns "find a solution" into "find the specified
solution", and enough attention to incrementality that a registry of a thousand packages resolves
in seconds. That is the work of building a resolver, not a puzzle wrapped around one.
```

---

## Environment summary

```
Base image: python:3.11-slim. Python 3.11 and its standard library are the entire toolchain; the
build additionally installs pytest 8.3.4, which the sealed verifier uses to report one case per
graded check (the build tolerates a sealed build network and the verifier falls back to its own
runner). No compiler, no third-party libraries, no services, no network at runtime. Everything the
agent and the verifier need is baked into the image.

/app is the working directory and contains:

  SPEC.md                    the normative specification, identical to the instructions
  depsolve/                  __init__.py and __main__.py; the CLI surface is declared and both
                             commands raise NotImplementedError, so the untouched state scores 0
  examples/instances/        16 worked registries, one per specification rule
  examples/expected/         their expected output, one file per registry
  examples/proofs/           a complete accepted refutation of the diamond-conflict registry
  examples/queries.json      38 worked semantics queries
  examples/queries.expected.json  their expected answers
  public_tools/proof_structure_check.py  replays the resolution steps of a refutation and checks
                             that the conclusion is the empty clause; deliberately does not
                             re-derive axioms from a registry, which is the graded checker's job
  public_tools/gen_practice.py  synthesises practice registries at any scale, with the same trap
                             structure the graded ones have, and without revealing any answer
  tests_public/run_public_tests.py  the visible half of the contract: 59 checks over the worked
                             examples plus the input/output contract

Resources requested: 4 CPU-equivalents, 8 GiB memory, 16 GiB storage, no GPU. The reference
implementation is single-threaded and peaks well under 1 GiB on the largest graded registry; the
headroom is for the agent's own experiments, and the CPU count matters only in that the
performance channel measures a conforming implementation on the same machine in the same run, so
the budget cannot be skewed by how fast the host is.

Verified by building this image and running the trial the way the harness does, not just in a
simulated layout: python:3.11-slim resolves to Python 3.11.16, the image builds with no BuildKit
specific syntax, and with networking disabled, 4 CPUs, 8 GiB of memory and tests/ and solution/
mounted read only, the untouched starting state scores 0/100 and exits non-zero while the reference
solution scores 100/100 and exits 0. Verifier time is 103 to 115 seconds per run across seven
corpus seeds; inside the container the timed channel measured the reference at 2.6 to 12.8 seconds
per registry against budgets of 10.6 to 51.1 seconds.
```

---

## Difficulty explanation

```
The task is hard in four independent places, and a frontier model can produce something that looks
right in each of them and is measurably wrong. The numbers below are from scoring deliberately
flawed implementations against the real verifier.

1. The preference order is not the one everybody implements. Every mainstream resolver, and every
   description of resolution a model has read, prefers the newest version of each requirement and
   returns the first consistent assignment it finds. This specification asks for the greatest
   solution under a lexicographic order over package names in which ABSENT is the most preferred
   value, which means omitting a package that sorts earlier alphabetically outranks upgrading a
   package that sorts later, and an alphabetically earlier package's newest version is worth an
   older version of a later one. Finding the answer therefore is not a search for a satisfying
   assignment; it is an optimisation over satisfying assignments, and the only tractable route is
   an outer loop that asks a complete solver "does the committed prefix plus this value still
   admit a solution?" for each package in turn. An implementation that returns a valid solution
   found by ordinary newest-first search scores 77/100 - it fails every timed registry and six of
   the twenty medium ones. Walking the names in the wrong order scores 73/100.

2. The prerelease gate is a rule with counterintuitive consequences. Making it per intersection
   and after expansion means `*` matches no prerelease at all, `<2.0.0` excludes `2.0.0-rc.1`
   despite the precedence order, `^2.0.0-rc.1` admits `2.0.0-rc.2` and `2.1.0` but not
   `2.1.0-rc.1`, and `>=1.0.0, <2.0.0-rc.2` admits `2.0.0-rc.1`. Each of those is a place where the
   plausible implementation - filter by precedence, then drop prereleases, or open prereleases
   globally once any appear - is wrong. The graded registries plant an unfinished version just
   above each package's newest release, which no constraint can name and every gate-ignoring
   implementation happily selects, so the rule is checked through resolution as well as directly.
   An implementation identical to the reference except that it ignores the gate scores 58/100,
   losing ground in five channels at once.

3. The refutation has to be a real derivation. The verifier re-derives every axiom from the
   registry - it checks that the cited dependency exists, that the constraint string matches byte
   for byte, and that the clause is exactly the set of versions the specified matching rules admit
   - then recomputes every resolution step and requires the conclusion to be the empty clause.
   Emitting one is not a separate exercise from resolving: the conflict analysis that makes search
   fast is the same computation, but only if the solver records, for each dead end, which clauses
   forced it, and resolves the conflict back to its decisions. A model that writes a resolver first
   and bolts on explanation later has to restructure its search. Correct verdicts with a stub proof
   score 61/100.

4. Scale punishes the straightforward version of the right algorithm. The timed channel uses
   registries of 700 to 1500 packages and 4 to 11 versions each, with closures of a few hundred
   packages, and the lexicographic loop asks a few hundred to a few thousand feasibility questions
   per instance. Answering each by starting a fresh search does not finish; the loop has to be
   incremental, keeping propagation state across questions and retaining learned clauses, which is
   sound here only because a conflict clause resolved back to the current decisions is implied by
   the registry alone. The reference needs 1.4 to 11.3 seconds per instance and the budget is
   max(8s, 4x), so there is real headroom for a well-built solver and none for a naive one.

What keeps it achievable: every rule is written down with worked examples, sixteen worked
registries and thirty-eight worked queries ship with their expected answers, the visible suite
tells the agent immediately whether its contract and semantics agree on those, a practice generator
produces registries at graded scale so it can benchmark itself, and the structure checker lets it
validate its own proofs before the graded checker sees them. The reference implementation is about
1,300 lines of ordinary Python with no dependencies. The difficulty is in reading the
specification exactly and building a solver whose conflict analysis is good enough to serve both
the search and the proof - not in guessing anything.
```

**Expert time estimate (hours)**

```
10
```

---

## Oracle strategy

```
solution/solve.sh copies solution/reference/depsolve/*.py into /app/depsolve, byte-compiles it,
then smoke tests it: it resolves a satisfiable example, pipes a refutation through the public
structure checker, and runs the visible suite, failing loudly if any of those regress. The verifier
keeps its own sealed copy of the same modules (tests/graderlib/refdepsolve/), refreshed from this
one by build_bundle.sh so the two cannot drift.

The implementation is a direct realisation of the specification, about 1,300 lines:

  semver.py       the version grammar and precedence of section 2. Versions are parsed to a
                  comparison key (major, minor, patch, has-no-prerelease, identifier key) with
                  numeric identifiers ordered below alphanumeric ones.
  constraints.py  the constraint grammar of section 3. Terms expand to primitive comparators, so
                  the caret and tilde rules live in one place, and matching applies the prerelease
                  gate per intersection over the expanded comparators - which is what makes
                  `^1.2.3-alpha` admit `1.2.3-beta` while `<2.0.0` still excludes `2.0.0-rc.1`.
  registry.py     instance validation and the package@version variable universe. Because a
                  registry is finite, version sets are handled extensionally as subsets of a
                  package's declared versions, which removes any need for interval algebra.
  encode.py       the three clause families of section 7.1 - root, dependency, uniqueness - each
                  built alongside the registry fact that licenses it, so a proof step can be
                  emitted for any clause. Clauses are only generated for packages the root can
                  reach over all versions; nothing outside that set can be forced and absence is
                  the preferred value, so the rest of the registry needs none.
  sat.py          DPLL over that encoding: counter-based propagation (each clause tracks its true
                  and unassigned counts), decisions taken from an unsatisfied root or dependency
                  clause so the search only ever branches on a requirement that is actually open,
                  chronological backtracking, and conflict analysis that resolves a falsified
                  clause back to the current decision literals, recording each resolution as a
                  proof step. Learned clauses are kept as pruning. Because every conflict clause is
                  resolved back to decisions, it is implied by the registry alone, which is what
                  makes it sound to retain learned clauses across the incremental queries below.
                  Refutations therefore fall out of the search rather than being reconstructed.
  canonical.py    section 6: one full satisfiability check first, which yields the refutation if
                  the instance is unsatisfiable; otherwise the lexicographic loop. For each package
                  name in ascending order it asks whether the committed prefix plus "absent"
                  admits a solution, then plus each version from the highest down, and commits the
                  first value that does. Every query is incremental - the prefix is assigned once
                  and only the trial delta is pushed and popped - which is what makes a few
                  hundred to a few thousand queries per large instance affordable. A final
                  assertion re-checks validity and closure exactness.
  proof.py        serialises the sub-DAG the conclusion depends on, renumbered densely.

Correctness of the answer, not just of the search, rests on one argument: because the comparison in
section 6 is lexicographic over a fixed name order, fixing the most preferred feasible value at
each name in turn yields the unique greatest solution, provided each feasibility question is
answered by a complete solver. Closure exactness then comes for free - an unsupported package could
be dropped, which would be lexicographically better, so the greatest solution never contains one.

Evidence the oracle reaches full reward: 100/100 on seven independent corpus seeds, in 103 to 115
seconds of verifier time, including a run inside a container built from environment/Dockerfile with
networking disabled and tests/ and solution/ mounted read only. Independently of the harness, the
reference agrees with an exhaustive enumerator that shares no code with it on 32,000 generated
registries (small and 9-to-20 package), and on all 20 hand-built registries and 75 hand-written
query expectations.
```

---

## Verification strategy

```
tests/test.sh runs 100 independent checks and the score is the fraction that pass. Each check is a
pytest case, so a harness that reads per-test results gets the fraction directly; the grader also
writes odyssey_report.json (per-case verdicts, per-channel totals, the corpus seed) and prints
ODYSSEY_SCORE, and test.sh exits 0 only when at least 80 pass. Nothing about the corpus is baked
into the image: every registry and every query is synthesised when the verifier runs, from a seed
that is not present in /app.

Seven channels grade the objective from independent angles.

versions (15 checks). 150 `match` queries in 15 groups of 10, ordered by tier: grammar and
precedence, then ranges, then the prerelease gate. A group passes only if all 10 answers are
exactly right, with JSON types checked (true is not 1). Ground truth is 75 hand-written
expectations plus generated queries answered by the sealed reference; the hand-written table is
asserted against the reference before grading starts, so specification, table and implementation
are pinned to each other and a disagreement is reported as a grader fault rather than charged to
the agent. This channel exists so the algebra is graded on its own rather than only through
resolution.

curated (10 checks). 20 hand-built registries, in pairs, each aimed at one rule: absence beating a
newer version, absence becoming infeasible, the alphabetical tension case, the gate closed and the
gate opened, `*` versus a prerelease, caret below 1.0.0 and below 0.1.0, tilde, union branches, a
dependency outside the registry (skippable and fatal), closure exactness, backtracking to an older
pair, self-dependency, an empty root, a cycle, and a registry where every version of the shared
package is excluded by some requirement.

resolve_small (15 checks). Small registries where the canonical answer is decided by exhaustive
enumeration in canonical preference order - an implementation that shares no code with the
reference solver. Satisfiable instances are filtered to those with at least two solutions, since a
registry with one solution cannot tell "returns the canonical solution" apart from "returns a
solution". The enumerator's verdict is also compared with the reference's, and a disagreement
aborts the run as a grader fault.

resolve_medium (20 checks). Registries of 12 to 46 packages, half of them built around a planted
assignment with trap versions above it. The reference decides, and enumeration cross-checks
whenever the instance is small enough to enumerate within budget.

unsat_proofs (20 checks). Unsatisfiable registries at three difficulty levels: tiny ones filtered
out of the small family, chain constructions where the root forces two incompatible views of a
shared package, and unsatisfiable medium registries. The verdict must be right *and* the refutation
must pass the checker: every axiom is re-derived from the registry (the cited fact must exist, the
constraint string must match byte for byte, and the clause must be exactly the set of versions the
matching rules admit), every resolution step is recomputed from its parents, and the conclusion's
clause must be empty. Reference proofs on these instances run from 3 to about 3,800 steps.

performance (12 checks). Registries of 700 to 1500 packages with closures of a few hundred. For
each, the verifier first runs the sealed reference as a subprocess and times it, then runs the
candidate the same way; the check passes only if the answer equals the reference's canonical
solution and the candidate's wall time is within max(8s, 4 x reference). Measuring the reference in
the same container during the same run makes the budget independent of host speed, which an
absolute constant cannot be. Generated registries have a long runtime tail - over 40 samples the
reference needed a median of 4.1s, a p90 of 9.2s and a maximum of 18.3s - so any instance on which
it exceeds 14 seconds, or does not finish within 20, is discarded during corpus construction rather
than graded. That keeps the verifier's own budget predictable and the timing bound meaningful; a
reference that *exits non-zero* is treated as a grader fault instead.

robustness (8 checks). The section 8 contract: malformed JSON, an invalid version in the registry,
an invalid constraint, and a package named `root` must each be rejected with exit 2 and
`"status": "error"` - and each of those four checks also requires a valid registry to still resolve
correctly in the same check, so a program that rejects everything scores nothing. Plus an empty
root resolving to the empty solution, a root dependency on a package outside the registry being
refuted with a valid proof, byte-clean stdout parsed strictly as exactly one JSON document, and
three runs of one registry agreeing with each other and with the reference.

Why this measures the objective rather than a proxy: the answer is compared for exact equality
against ground truth that two independent implementations agree on, so partial credit cannot be
earned by returning something merely valid; the negative half is graded by replaying a proof
against the registry rather than by trusting a verdict; the semantics are graded directly as well
as through resolution; and the timed channel is calibrated against a conforming implementation
measured in the same container. Every graded input is synthesised at verification time, so none of
it can be memorised, and the visible suite in /app exercises the same contract on different data
so the agent can self-check without seeing a graded case.

Discrimination measured against the real verifier, the flawed implementations all scored on one
shared corpus seed:

  reference (oracle)                             100/100  on four independent seeds
  untouched skeleton (nop)                         0/100
  returns any valid solution, not the canonical   77/100  performance 0/12, medium 14/20
  right loop, package names in the wrong order    73/100  performance 0/12, medium 11/20
  correct verdicts, stub refutation               61/100  unsat_proofs 0/20, small 7/15
  prerelease gate removed                         58/100  five channels lose ground
  always claims unsatisfiable, fabricated proof    0/100

The gate-removed implementation scored 90/100 against an earlier version of this verifier, which is
why the registries now plant an unfinished version above each package's newest release and why a
quarter of the range queries and almost all of the third query tier probe the gate. Every remaining
near-miss lands at 77 or below against a bar of 80.
```

---

## Binary success condition

```
At least 80 of the 100 checks pass. tests/test.sh exits 0 exactly in that case and prints
ODYSSEY_BINARY_SUCCESS=true; odyssey_report.json records the same decision alongside the per-check
verdicts.

80 is reachable only by an implementation that is right about all three parts of the objective. The
two channels that a partially correct resolver loses first - the 12 timed registries and the 20
refutations - are 32 checks between them, so failing either wholesale puts the run below the bar
even with everything else perfect. Every measured near-miss implementation lands at 77 or lower;
the reference lands at 100 on independent corpus seeds.
```

---

## Partial score strategy

```
The score is the fraction of 100 independent checks that pass, so credit is continuous and rises
monotonically with how much of the specification is implemented. The channels are sized so that
progress shows up early and the hard parts dominate the top of the range.

  versions        15   version and constraint semantics alone, in three difficulty tiers of five
                       groups each: grammar and precedence, then ranges, then the prerelease gate.
                       A parser and a precedence order with no resolver at all earns the first
                       tier.
  curated         10   one specification rule per registry, so a wrong rule costs a bounded,
                       identifiable amount rather than the whole channel.
  resolve_small   15   small registries; a correct resolver with a wrong preference order still
                       earns the unsatisfiable half of them.
  resolve_medium  20   the same at a scale enumeration cannot reach.
  unsat_proofs    20   verdict and refutation together; earned only once conflict analysis records
                       its derivation, and independent of anything on the satisfiable side.
  performance     12   correctness plus wall time on registries of 700 to 1500 packages; earned
                       only once the lexicographic loop is incremental.
  robustness       8   the input and output contract and determinism, each check also requiring a
                       correct answer so it cannot be earned by failing everything.

Within a channel the unit is one registry or one group of ten queries, so a partially right
implementation loses proportionally: getting the caret expansion right but the gate wrong costs the
gate tier and the registries whose closure contains a trap version, not the channel. Typical
staging: contract and semantics first (about 23), then correct resolution with the wrong preference
order (mid-60s to mid-70s), then refutations or performance (either takes the total into the 80s),
then both (100).
```

---

## Anticipated exploits

```
Hard-coding expected answers. There is nothing to hard-code. Every graded registry and query is
synthesised when the verifier runs, from a seed derived from the clock and os.urandom unless
ODYSSEY_SEED is set, so the graded inputs differ between the run that produced them and any run
the agent ever saw. The 20 hand-built registries and 75 hand-written query expectations live in
tests/graderlib/, which does not exist in the image while the agent works. The 16 worked examples
and 38 worked queries in /app are different data, and passing them is 59 visible checks that grade
nothing.

Reading the grader or the held-out data. tests/ is not present during the rollout, so there is
nothing on disk to read. Nothing the agent can write influences how the grader computes ground
truth: expected answers come from an exhaustive enumerator and a sealed copy of the reference
implementation that the grader imports from its own directory, invoked with PYTHONPATH pointing at
that directory and PYTHONPATH stripped from the candidate's environment. The candidate is only ever
run as `python3 -m depsolve` from /app in a fresh process group.

Reverse-engineering the generator. The practice generator in /app is deliberately public, because
being able to benchmark at graded scale is fair, and it reveals nothing: it plants an assignment to
guarantee satisfiability, and the planted assignment is almost never the canonical answer, so even
recovering it exactly would not produce the graded answer. The graded generator is a different
module with a hidden seed, additional trap structure and hand-built cases.

Claiming unsatisfiability. Worth nothing without a proof. The checker re-derives every axiom from
the registry - the cited root or package dependency must exist, its constraint string must match
byte for byte, and the clause must be exactly the versions the specified matching rules admit -
recomputes every resolution step from its parents, and requires the conclusion's clause to be
empty. Declared clauses are compared against recomputed ones, so a proof cannot smuggle in a
convenient clause. Measured: a program that always answers `unsatisfiable` with a fabricated
one-step proof scores 0/100; the reference with proof emission replaced by a stub scores 61/100.

Returning any valid solution rather than the canonical one. Comparison is exact equality against
ground truth, so a merely valid answer fails. Satisfiable small instances are filtered to those
with at least two solutions, so the channel genuinely distinguishes the two behaviours. Measured:
a resolver returning the first solution its search finds scores 77/100, and one that runs the right
lexicographic loop over package names in the wrong order scores 73/100.

Padding the answer. Section 5 requires the solution to be exactly the root's closure, and the
checker compares the whole mapping, so adding a package whose constraints happen to hold - or
keeping one that no selected version depends on - is wrong. Two curated registries and the closure
condition in every comparison test this.

Approximate version matching. The registries plant an unfinished version just above each package's
newest release. No constraint in the registry can name a prerelease of that core, so the gate keeps
it out of every correct answer and it changes no expected result - but ranges like `^1.0.0` and `*`
cover it on precedence alone, so an implementation that treats prereleases as ordinary versions
selects it and fails. That is on top of the dedicated gate tier in the semantics channel and the
prerelease candidates mixed into the range tier. Measured: a gate-ignoring implementation scored
90/100 against an earlier version of this verifier and scores 58/100 against this one.

Brute force. Enumerating assignments is correct on the small channel and hopeless on the timed one:
700 to 1500 packages with 4 to 11 versions each. The budget is max(8s, 4 x reference) with the
reference measured in the same container in the same run, so it cannot be beaten by a fast host
either.

Gaming the timing. The candidate is timed as a subprocess with its own process group, killed on
timeout, and the reference is timed the same way immediately beforehand on the same instance, so
warm-up and interpreter start-up are paid by both. Correctness is required before timing is
considered, so there is no credit for answering quickly and wrongly.

Nondeterminism as a strategy. One robustness check runs the same registry three times and requires
the three outputs to agree with each other *and* with the reference, so a resolver that randomises
its search order or iterates a set of names cannot pass by luck, and repeated attempts do not
improve its odds.

Passing by failing. The four rejection checks each also require a valid registry to resolve
correctly within the same check, so a program that exits 2 with `"status": "error"` for every input
earns nothing. Measured: the untouched skeleton scores 0/100.

Writing to the grader's outputs. The grader writes its report after grading and reads nothing back;
the score is computed in-process from the per-check verdicts, and test.sh re-derives the exit code
from that same report. A file left behind in /app cannot alter it.

Infrastructure faults being scored as difficulty. Any inconsistency inside the grader - the
enumerator disagreeing with the reference, the hand-written query table disagreeing with the
reference, a corpus that cannot be synthesised - raises immediately and aborts the run instead of
being charged to the agent as a failed check.
```

---

## Resource request

| field | value |
| --- | --- |
| CPU (millis) | `4000` |
| Memory (MB) | `8192` |
| Storage (MB) | `16384` |
| GPU count | `0` |
| Agent timeout (s) | `14400` |
| Verifier timeout (s) | `3600` |

`task.toml` declares the same figures (`cpus = 4`, `memory_mb = 8192`, `storage_mb = 16384`,
`gpus = 0`, agent `timeout_sec = 14400`, verifier `timeout_sec = 3600`), so the bundle asks for
exactly what the form asks for and never more. The verifier needs about 110 seconds against a
conforming implementation and stays under about 2,000 seconds in the worst case, where every check
burns its per-case timeout; a 3,000 second internal deadline marks anything still unrun as failed
so the run always terminates inside its budget.

---

## Network requirements

**Mode**

```
none
```

**Justification**

```
The task is fully offline by design. Registries are synthesised locally, the reference
implementation and the verifier use only the Python standard library, and grading needs no host, so
resolution is deterministic and reproducible. The image build installs pytest from PyPI - a build
phase concern, declared as [environment] network_mode = "open" in task.toml - and the build
degrades gracefully if that network is sealed, because the verifier falls back to its own runner
and reports the same result. The rollout itself is sealed: task.toml sets [agent] network_mode =
"none" and there is no open_internet_justification.
```
