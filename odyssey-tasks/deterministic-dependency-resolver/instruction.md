# Build a deterministic dependency resolver with machine-checkable refutations

`/app` holds the skeleton of `depsolve`, the resolver a package manager would call to turn a
registry snapshot and a set of root requirements into a lockfile. Two things about it are unusual,
and both are the point of this task.

**Its answer is pinned by a specification, not by a heuristic.** A registry usually admits many
valid solutions. Real resolvers pick one by whatever order their search happens to take, which is
why two versions of the same tool can produce different lockfiles from identical inputs. Here the
accepted answer is defined outright: of all valid solutions, return the greatest one under a
declared preference order (section 6). One specific mapping is correct and every other valid
mapping is wrong, so "it resolves" is not the bar - it has to resolve to *that* answer.

**When there is no answer, it has to prove it.** Reporting `unsatisfiable` earns nothing on its
own. The resolver must emit a refutation: a resolution derivation whose leaves are facts read back
out of the registry and whose conclusion is the empty clause (section 7). The verifier replays
every step against the registry, so a guessed verdict cannot pass.

Both requirements exist for the same reason a real toolchain would want them. A resolution that is
reproducible from a specification can be cached, diffed and audited; a failure that comes with a
derivation can be explained to the user who has to fix it, instead of being reported as "could not
resolve dependencies". Getting there means writing a real version-set algebra, a search that
propagates and learns from its dead ends, and an outer optimisation loop that turns "find a
solution" into "find *the* solution" - at a scale where doing any of those naively does not
finish.

## What you have to produce

* `python3 -m depsolve solve INSTANCE` - print the canonical solution, or `unsatisfiable` with a
  refutation. Exit 0. Reject a malformed instance with exit 2.
* `python3 -m depsolve match QUERIES` - answer version and constraint semantics queries, so the
  algebra underneath is graded on its own.

Everything you need is on disk. `/app/SPEC.md` is this document; `/app/examples` holds sixteen
worked registries and thirty-eight worked queries with their expected answers, including a complete
accepted refutation; `/app/tests_public` runs the visible half of the contract against them;
`/app/public_tools` has a proof structure checker and a practice-instance generator you can point
at any scale you like.

The graded corpora are synthesised when the verifier runs, from a seed that is not in this image,
and the decisive cases are hand-built and live with the verifier. There is no expected answer
anywhere in `/app` to find, so the only way through is an implementation that follows the
specification below. Read it in full before you start: several of its rules - the prerelease gate
in section 3.3 and the preference order in section 6 - are precisely the places where a plausible
implementation is a wrong one.

## 1. The deliverable

Build `depsolve`, a dependency resolver, in `/app`. It must be runnable from `/app` as:

```
python3 -m depsolve solve   INSTANCE_FILE
python3 -m depsolve match   QUERY_FILE
```

Python 3.11 with the standard library only. There is no network access at any point. How you
organise the code inside `/app` is up to you; only the two commands above, their exit codes and
their stdout are contractual.

`solve` reads a registry and prints either the **canonical solution** (section 6) or a
machine-checkable **refutation** proving no solution exists (section 7). `match` answers
questions about version and constraint semantics (sections 2 and 3) and exists so that the
semantic core can be graded on its own.

Sections 2 to 8 are normative: they define exactly one correct answer for every input. Where this
document and any example disagree, this document wins - but they do not disagree, and the examples
in `/app/examples` were generated from a conforming implementation.

## 2. Versions

### 2.1 Grammar

```
version    := core ( "-" prerelease )?
core       := number "." number "." number
number     := "0" | [1-9] [0-9]*
prerelease := identifier ( "." identifier )*
identifier := [0-9A-Za-z-]+
```

Additional rules, all of which make an otherwise well-formed string **invalid**:

* a numeric part with a leading zero (`01.2.3`, `1.02.3`) - `0` itself is fine;
* fewer or more than three numeric parts (`1.2`, `1.2.3.4`);
* build metadata - a `+` anywhere in the string (`1.2.3+build.5`);
* an empty prerelease (`1.2.3-`) or an empty identifier (`1.2.3-alpha..1`);
* a prerelease identifier that is all digits and has a leading zero (`1.2.3-01`) - `1.2.3-0` is
  fine, and `1.2.3-0a` is fine because it is not all digits;
* any leading or trailing whitespace, and any prefix such as `v1.2.3`.

Prerelease identifiers are case sensitive, so `1.2.3-RC.1` is valid and is *not* the same version
as `1.2.3-rc.1`.

### 2.2 Precedence

To compare two versions:

1. Compare `major`, then `minor`, then `patch`, numerically.
2. If the cores are equal, a version with **no** prerelease is greater than one with a
   prerelease.
3. If both have prereleases, compare identifiers pairwise from the left:
   * both numeric: compare numerically;
   * one numeric, one not: the numeric identifier is the smaller;
   * neither numeric: compare as ASCII byte strings (so `RC` < `rc`).
4. If every identifier of the shorter list equals its counterpart, the shorter list is the
   smaller (`1.0.0-rc` < `1.0.0-rc.0`).

Two versions are equal only when their cores and their full identifier lists are identical. This
is semver 2.0.0 precedence with build metadata removed from the language.

## 3. Constraints

### 3.1 Grammar

```
constraint   := intersection ( "||" intersection )*
intersection := term ( "," term )*
term         := "*" | operator? version
operator     := ">=" | ">" | "<=" | "<" | "=" | "^" | "~"
```

`,` reads as *and*, `||` reads as *or*. Runs of spaces and tabs around `||`, `,`, an operator and
a version are ignored, so `>= 1.2.3` and `>=1.2.3` are the same constraint. A term with no
operator means `=`.

A constraint is **invalid** if it is empty or only whitespace, if any union branch or term is
empty (`^1.0.0 ||`, `>=1.0.0,`, `, ^1.0.0`), if a single `|` appears, if a term's version is not a
complete valid version by section 2 (`>=1.2`, `^1`, `1.x`, `latest`, `^01.0.0`), or if it uses any
operator not listed above (`~>1.2.3`, `==1.0.0`, `!=1.0.0`, `1.2.3 - 2.0.0`). Two comparators must
be separated by `,`: `>=1.0.0 <2.0.0` is invalid.

### 3.2 Expansion

Before matching, every term becomes zero or more *comparators*, each an operator in
`{>=, >, <=, <, =}` plus a version:

| term | comparators |
| --- | --- |
| `*` | none - it constrains nothing |
| `V` | `=V` |
| `>=V`, `>V`, `<=V`, `<V`, `=V` | itself |
| `^V`, `major > 0` | `>=V`, `<(major+1).0.0` |
| `^V`, `major = 0`, `minor > 0` | `>=V`, `<0.(minor+1).0` |
| `^V`, `major = 0`, `minor = 0` | `>=V`, `<0.0.(patch+1)` |
| `~V` | `>=V`, `<major.(minor+1).0` |

So `^1.2.3` is `>=1.2.3, <2.0.0`; `^0.4.2` is `>=0.4.2, <0.5.0`; `^0.0.7` is `>=0.0.7, <0.0.8`;
and `~2.3.1` is `>=2.3.1, <2.4.0`.

### 3.3 Matching, and the prerelease gate

A version `W` matches a constraint when it matches **at least one** of its intersections. `W`
matches an intersection `I` when both hold:

1. every comparator of `I` is true of `W` under the precedence order of section 2.2; and
2. **the prerelease gate** - if `W` has a prerelease, then at least one comparator of `I` must
   have an operand that itself has a prerelease *and* whose core triple equals `W`'s core triple.

A version without a prerelease is subject only to rule 1.

The gate is what keeps unfinished versions out of a resolution unless they were asked for by name.
Because it is evaluated per intersection, and after expansion, it has consequences worth stating
outright:

* `*` never matches a prerelease at all: it has no comparators, so nothing can open the gate.
* `>=1.0.0` does not match `2.0.0-rc.1`, and `<2.0.0` does not match `2.0.0-rc.1` either, even
  though `2.0.0-rc.1 < 2.0.0` by precedence.
* `^2.0.0-rc.1` expands to `>=2.0.0-rc.1, <3.0.0`; the first comparator names a prerelease of core
  `2.0.0`, so `2.0.0-rc.2` matches - but `2.1.0-rc.1` does not, because its core is `2.1.0`.
  `2.1.0` itself does match: it is not a prerelease.
* `>=1.0.0, <2.0.0-rc.2` matches `2.0.0-rc.1`: the second comparator opens core `2.0.0`.
* `=1.0.0` does not match `1.0.0-rc.1`; `=1.0.0-rc.1` does.
* Opening a core does not lower the bounds: `>=1.0.0-rc.2` still excludes `1.0.0-rc.1`.

## 4. Instances

An instance is one JSON object:

```json
{
  "root": {
    "dependencies": { "ripple-http": "^1.0.0" }
  },
  "packages": {
    "ripple-http": {
      "1.0.0": { "sable-json": "^2.0.0" },
      "1.2.0": { "sable-json": "^2.1.0" }
    },
    "sable-json": { "2.0.0": {}, "2.1.0": {}, "3.0.0": {} }
  }
}
```

* `root` is required and is an object. Its `dependencies` is an optional object mapping package
  name to constraint; a missing or empty object means the root requires nothing.
* `packages` is required and maps a package name to an object whose keys are that package's
  version strings and whose values are that version's dependency object (name to constraint).
* A package name matches `[a-z0-9]([a-z0-9-]*[a-z0-9])?`. The name `root` is reserved and may not
  appear in `packages`.
* Unrecognised keys at the top level are ignored, so graders may attach metadata.

The instance is **invalid** - and section 8 says what to do about it - if it is not JSON, if
`root` or `packages` is missing or of the wrong type, if any package name is malformed or
reserved, if any version key is not a valid version by section 2, or if any constraint is not a
valid constraint by section 3.

A dependency may name a package that is not in `packages`, and a constraint may match none of a
package's versions. Neither is an error: it simply means the depending version can never be
selected. A package may depend on itself, and dependency cycles are allowed.

## 5. Solutions

A **solution** is a mapping from package names to versions such that:

1. for every root dependency `(q, R)`, `q` is in the mapping and its version matches `R`;
2. for every entry `p -> v` in the mapping and every dependency `(q, R)` declared by `p@v`, `q` is
   in the mapping and its version matches `R`;
3. the mapping is exactly the root's closure: every package in it is reachable from the root by
   following the dependencies of the *selected* versions, and no other package appears.

Because a mapping holds one version per name, selecting two versions of a package is impossible by
construction. Condition 3 is what rules out padding an answer with packages nobody asked for, and
it is checked: a superset of the closure is wrong even if every constraint in it happens to hold.

## 6. Canonical resolution

An instance usually has many solutions, and `solve` must return one specific one.

For a package name `n`, a **value** is either `ABSENT` or one of `n`'s versions. Values are
ordered by preference:

* `ABSENT` is the most preferred value;
* otherwise, the higher version by section 2.2 is more preferred.

Extend a solution `S` to every name in `packages` by `value(S, n) = S[n]` when `n` is in `S` and
`ABSENT` otherwise. To compare two solutions, walk the package names in **ascending byte order**
and stop at the first name where their values differ; the solution with the more preferred value
there is the better one. Two distinct solutions must differ at some name, so this is a total
order, and there is exactly one best solution.

**That solution is the canonical solution, and it is the only accepted answer.**

Read plainly, the rule says: keep the dependency footprint small, prefer new versions, and break
every remaining tie by package name. It has consequences that are easy to get wrong:

* With `root -> yarrow-cli ^1.0.0`, where `yarrow-cli@1.0.0` needs nothing and
  `yarrow-cli@1.1.0` needs `bright-extra ^1.0.0`, the answer is `yarrow-cli@1.0.0` **alone**.
  `bright-extra` sorts before `yarrow-cli`, and leaving it out beats every version of it, so the
  older `yarrow-cli` wins. Preferring the newest version of a root dependency is *not* the rule.
* With `root -> amber-lib ^1.0.0, zenith-app ^1.0.0`, where `zenith-app@1.0.0` needs
  `amber-lib =1.1.0` and `zenith-app@1.1.0` needs `amber-lib =1.0.0`, the answer pairs
  `amber-lib@1.1.0` with `zenith-app@1.0.0`. The earlier name is decided first and the later name
  pays for it.
* Only *reachability* decides whether a package can be absent. A package no selected version
  depends on is always absent, whatever versions it offers.

`/app/examples` contains sixteen worked instances, including all of the above.

## 7. Refutations

When no solution exists, `solve` must print `"status": "unsatisfiable"` **and** a proof. Claiming
unsatisfiability without a valid proof scores nothing, so the verifier never has to trust the
verdict.

### 7.1 The proof system

A **literal** is `+name@version` ("this package is selected at this version") or `-name@version`
("it is not"). A **clause** is a set of literals, read as a disjunction: at least one holds. A
proof is a list of steps; each step states a clause and how it was obtained. Clause order and
duplicate literals do not matter - a clause is a set.

Three kinds of step are **axioms**, each licensed by a fact in the registry. The verifier
recomputes the clause from the registry itself, using the matching rules of section 3, and rejects
the step if it differs. Let `match(q, R)` be the versions of `q` that match `R`.

| kind | fields | licensed when | clause |
| --- | --- | --- | --- |
| `root` | `dependency`, `constraint` | the root depends on `dependency` with exactly this constraint string | `{ +dependency@w : w in match(dependency, constraint) }` |
| `dependency` | `package`, `version`, `dependency`, `constraint` | `package@version` exists and declares exactly this constraint on `dependency` | `{ -package@version } u { +dependency@w : w in match(dependency, constraint) }` |
| `unique` | `package`, `versions` (exactly two, distinct, both existing) | always | `{ -package@v1, -package@v2 }` |

A `root` or `dependency` axiom whose match set is empty is legal and useful: it yields a unit or
empty clause. The `constraint` field must be the constraint string as it appears in the instance,
byte for byte.

The fourth kind of step is **resolution**:

| kind | fields | requirement | clause |
| --- | --- | --- | --- |
| `resolve` | `left`, `right` (earlier step ids), `pivot` (a `name@version`) | step `left` contains `+pivot` and step `right` contains `-pivot` | `(clause(left) \ {+pivot}) u (clause(right) \ {-pivot})` |

The proof is accepted when every step checks out and the clause of the step named by `conclusion`
is **empty**. An empty clause asserts that nothing holds, which is a contradiction, so the
registry has no solution.

### 7.2 Format

```json
{
  "steps": [
    {"id": 0, "kind": "root", "dependency": "fluent-app", "constraint": "^1.0.0",
     "clause": ["+fluent-app@1.0.0"]},
    {"id": 1, "kind": "dependency", "package": "fluent-app", "version": "1.0.0",
     "dependency": "indigo-shared", "constraint": "^1.0.0",
     "clause": ["-fluent-app@1.0.0", "+indigo-shared@1.0.0"]},
    {"id": 2, "kind": "unique", "package": "indigo-shared",
     "versions": ["1.0.0", "2.0.0"],
     "clause": ["-indigo-shared@1.0.0", "-indigo-shared@2.0.0"]},
    {"id": 3, "kind": "resolve", "left": 0, "right": 1, "pivot": "fluent-app@1.0.0",
     "clause": ["+indigo-shared@1.0.0"]}
  ],
  "conclusion": 3
}
```

`id` must equal the step's index in the array, and `left`/`right` must reference strictly earlier
steps, so a proof is a DAG in topological order. A proof may hold at most 200000 steps and 3000000
literals in total. `/app/examples/proofs/13-diamond-conflict.proof.json` is a complete, accepted
refutation of `/app/examples/instances/13-diamond-conflict.json`; `/app/public_tools/proof_structure_check.py`
replays the resolution steps of a proof for you.

Deriving a refutation is not a separate exercise from resolving. A solver that records, for each
dead end it reaches, which clauses forced it there is already building this DAG; the conflict
analysis that makes search fast is the same computation that makes the refutation.

## 8. The command line contract

### 8.1 `solve INSTANCE_FILE`

stdout must be exactly one JSON object and nothing else - no logs, no progress, no second
document. Anything you want to print for yourself goes to stderr, which is ignored.

| situation | stdout | exit |
| --- | --- | --- |
| a solution exists | `{"status": "ok", "solution": {name: version, ...}}` | 0 |
| no solution exists | `{"status": "unsatisfiable", "proof": {...}}` | 0 |
| the instance is invalid (section 4), or the file is missing or unreadable | `{"status": "error", "message": "..."}` | 2 |

`solution` holds one entry per package in the answer; key order is irrelevant. An instance with no
root dependencies is satisfiable with the empty solution.

### 8.2 `match QUERY_FILE`

The file is `{"queries": [...]}`. Answer every query, in order, as
`{"status": "ok", "answers": [...]}` with exit 0. Each answer must carry the `id` of its query,
copied unchanged, plus the field named below. Extra fields are ignored.

| `kind` | fields | answer |
| --- | --- | --- |
| `version_valid` | `input` | `"ok"`: is `input` a valid version by section 2.1? |
| `constraint_valid` | `input` | `"ok"`: is `input` a valid constraint by section 3.1? |
| `compare` | `left`, `right` (both valid) | `"result"`: `-1`, `0` or `1` for `left` against `right` |
| `matches` | `constraint`, `version` (both valid) | `"matches"`: does `version` match `constraint`? |
| `filter` | `constraint`, `versions` (all valid) | `"versions"`: the matching members, in input order |
| `sort` | `versions` (all valid) | `"versions"`: ascending by precedence |

`ok` and `matches` must be JSON booleans and `result` a JSON number; `true` and `1` are not
interchangeable. If the query file itself is unreadable or is not shaped as above, print
`{"status": "error", "message": "..."}` and exit 2.

### 8.3 Anything else

An unknown command, a missing argument or an extra argument: exit 2. Nothing else is required of
these cases.

## 9. Rules of the environment

* Python 3.11 and its standard library only. No third-party packages, and no network at any point.
* Determinism is contractual: the same input must produce the same answer every time. Iterating a
  `set` of names or relying on hash order is the usual way this breaks.
* Work inside `/app`. `/app/tests_public` and `/app/examples` are yours to read and change; the
  graded tests are not present while you work and are not derived from those files.
* Nothing in the image tells you a graded answer, and nothing you can write can affect how the
  grader computes one.

## 10. How this is graded

The verifier runs **100 independent checks** and the score is the fraction that pass. Anything at
80 or above counts as solving the task. The checks are:

| channel | checks | what it does |
| --- | --- | --- |
| `versions` | 15 | 150 `match` queries in 15 groups of 10, ordered from grammar and precedence, through ranges, to the prerelease gate. A group passes only if all 10 are exactly right. |
| `curated` | 10 | 20 hand-built registries, each aimed at one rule of sections 3 to 6, in pairs. |
| `resolve_small` | 15 | Small registries where the canonical answer is decided by exhaustive enumeration, independently of any solver. |
| `resolve_medium` | 20 | Registries of 12 to 46 packages; the answer must match exactly. |
| `unsat_proofs` | 20 | Unsatisfiable registries. The verdict must be right **and** the refutation must pass the checker of section 7. |
| `performance` | 12 | Registries of 700 to 1500 packages. The answer must be right and must arrive within `max(8s, 4x)` where `x` is the time a conforming implementation needs on the same machine, measured during the same run. |
| `robustness` | 8 | The contract of section 8: rejecting malformed instances *and* still solving a valid one, an empty root, a root dependency on an unknown package, byte-clean stdout, and three runs of one instance agreeing. |

Every registry and every query is synthesised when the verifier runs, from a seed that is not in
this image, so no expected answer can be memorised - and the hand-built cases live with the
verifier, not here. `/app/tests_public` is the visible half: it exercises the same contract on the
sixteen worked examples and the thirty-eight worked queries in `/app/examples`, and passing it is
a floor, not a finish line. `/app/public_tools/gen_practice.py` will synthesise as many extra
practice registries as you like, at any scale, if you want to benchmark yourself before the timed
channel does.

The performance budget is stated relative to a conforming implementation measured in your own
container, so it does not depend on how fast the machine is. For scale: on a registry of about a
thousand packages the answer is a few hundred packages wide, and a resolver that answers each
"could this package take this value?" question by starting a fresh search will not finish in time,
while one that keeps its propagation state and remembers why previous attempts failed has room to
spare.
