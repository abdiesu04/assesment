"""Canonical resolution.

The canonical solution is the greatest valid solution under the ordering of
SPEC.md section 6: walk package names in ascending byte order and prefer, at
each name, absence first and then the highest version. Because the comparison is
lexicographic over a fixed name order, the greedy loop below is exact provided
each feasibility question is answered by a complete solver: fix the best value
that still admits a solution, then move on.
"""

from __future__ import annotations

from .encode import build_solver
from .proof import emit_refutation

__all__ = ["resolve", "closure_of"]


def closure_of(instance, selection):
    """The set of packages reachable from the root under ``selection``."""
    reachable = set()
    queue = []
    for name in instance.root_deps:
        if name in selection:
            reachable.add(name)
            queue.append(name)
    while queue:
        name = queue.pop()
        package = instance.packages[name]
        for dep_name in package.deps[selection[name]]:
            if dep_name in selection and dep_name not in reachable:
                reachable.add(dep_name)
                queue.append(dep_name)
    return reachable


def _verify(instance, selection):
    """Cheap self-check: the selection is valid and its closure is exact."""
    for name, constraint in instance.root_deps.items():
        chosen = selection.get(name)
        if chosen is None or not constraint.matches(chosen):
            raise AssertionError("root dependency on %s unsatisfied" % (name,))
    for name, version in selection.items():
        for dep_name, constraint in instance.packages[name].deps[version].items():
            chosen = selection.get(dep_name)
            if chosen is None or not constraint.matches(chosen):
                raise AssertionError(
                    "dependency %s@%s -> %s unsatisfied" % (name, version, dep_name)
                )
    if closure_of(instance, selection) != set(selection):
        raise AssertionError("selection is not exactly the root closure")


def resolve(instance, want_proof=True):
    """Return ``{"status": "ok", ...}`` or ``{"status": "unsatisfiable", ...}``."""
    solver = build_solver(instance, log_proof=want_proof)
    conflict = solver.initialize()
    if conflict is None:
        conflict = solver.propagate()
    if conflict is not None:
        _, step = solver.analyze(conflict)
        return _unsat(instance, solver, step, want_proof)

    level0 = len(solver.trail)
    outcome = solver.search()
    if outcome is not None:
        return _unsat(instance, solver, outcome[1], want_proof)

    solver.backtrack(level0)
    solver.log_proof = False

    selection = {}
    for name in instance.names:
        ids = instance.vars_of[name]
        absent = [-var for var in ids]
        if solver.try_delta(absent):
            solver.commit(absent)
            continue
        chosen = None
        for var in reversed(ids):
            if solver.try_delta([var]):
                solver.commit([var])
                chosen = var
                break
        if chosen is None:
            raise AssertionError("no feasible value remained for %s" % (name,))
        selection[name] = instance.pair_of[chosen][1]

    _verify(instance, selection)
    return {
        "status": "ok",
        "solution": {name: str(version) for name, version in selection.items()},
    }


def _unsat(instance, solver, step, want_proof):
    result = {"status": "unsatisfiable"}
    if want_proof:
        result["proof"] = emit_refutation(instance, solver, step)
    return result
