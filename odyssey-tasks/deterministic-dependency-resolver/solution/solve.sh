#!/usr/bin/env bash
# Reference solution: install the conforming implementation and smoke test it.
#
# The implementation under reference/depsolve/ is the same code the verifier keeps
# a sealed copy of, so this run reaches full reward by construction. It is a
# straightforward realisation of SPEC.md:
#
#   semver.py      the version grammar and precedence of section 2
#   constraints.py the constraint grammar, the caret/tilde expansions and the
#                  per-intersection prerelease gate of section 3
#   registry.py    instance validation and the package@version variable universe
#   encode.py      the three clause families of section 7.1, each carrying the
#                  registry fact that licenses it, restricted to the packages the
#                  root can actually reach
#   sat.py         DPLL with counter based propagation, chronological
#                  backtracking, clause learning, and conflict analysis that
#                  resolves every conflict back to the current decisions - which
#                  is what makes the refutation fall out of the search
#   canonical.py   the lexicographic loop of section 6: ask the solver whether the
#                  committed prefix plus "absent", then plus each version from the
#                  highest down, still admits a solution, and commit the first
#                  answer that does. Incremental, so the prefix is never re-solved
#   proof.py       serialise the derivation the conclusion depends on
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="${ODYSSEY_APP_DIR:-/app}"

echo "installing depsolve into $APP"
mkdir -p "$APP/depsolve"
rm -f "$APP/depsolve"/*.py
cp "$HERE/reference/depsolve"/*.py "$APP/depsolve/"
find "$APP/depsolve" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true

cd "$APP"
python3 -m compileall -q depsolve

echo "smoke test: a satisfiable registry"
python3 -m depsolve solve examples/instances/01-basic-resolve.json

echo "smoke test: a refutation"
python3 -m depsolve solve examples/instances/13-diamond-conflict.json \
    | python3 public_tools/proof_structure_check.py -

echo "smoke test: the visible contract"
python3 tests_public/run_public_tests.py >/tmp/public-tests.log 2>&1 || {
    echo "the visible contract failed:" >&2
    tail -20 /tmp/public-tests.log >&2
    exit 1
}
tail -2 /tmp/public-tests.log

echo "reference solution installed"
