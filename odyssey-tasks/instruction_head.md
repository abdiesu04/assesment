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

