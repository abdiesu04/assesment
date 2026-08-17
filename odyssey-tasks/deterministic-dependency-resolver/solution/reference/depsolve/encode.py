"""Boolean encoding of a resolution instance.

One variable per ``package@version`` pair, and three families of clauses, each
recorded as a proof axiom so that a refutation can be replayed against the
registry:

* ``root``       - a root dependency must be met by some matching version.
* ``dependency`` - selecting ``p@v`` forces a matching version of each of its
  dependencies.
* ``unique``     - at most one version of a package may be selected.
"""

from __future__ import annotations

from .sat import Solver

__all__ = ["build_solver", "candidate_packages"]


def candidate_packages(instance):
    """Packages that could appear in some solution: reachable from the root over
    *every* version's dependencies. Nothing outside this set can be forced, and
    absence is the preferred value, so the rest of the registry needs no clauses.
    """
    reachable = set()
    queue = []
    for name in instance.root_deps:
        if name in instance.packages and name not in reachable:
            reachable.add(name)
            queue.append(name)
    while queue:
        name = queue.pop()
        package = instance.packages[name]
        for version in package.versions:
            for dep_name in package.deps[version]:
                if dep_name in instance.packages and dep_name not in reachable:
                    reachable.add(dep_name)
                    queue.append(dep_name)
    return reachable


def build_solver(instance, log_proof=True):
    solver = Solver(instance.num_vars, log_proof=log_proof)
    candidates = candidate_packages(instance)

    for name in sorted(instance.root_deps):
        constraint = instance.root_deps[name]
        lits = instance.matching_vars(name, constraint)
        step = solver.axiom(
            "root", {"dependency": name, "constraint": constraint.text}, lits
        )
        solver.add_clause(lits, step, category="root")

    for name in instance.names:
        if name not in candidates:
            continue
        package = instance.packages[name]
        for version in package.versions:
            owner = instance.var_of[(name, version)]
            deps = package.deps[version]
            for dep_name in sorted(deps):
                constraint = deps[dep_name]
                lits = [-owner] + instance.matching_vars(dep_name, constraint)
                step = solver.axiom(
                    "dependency",
                    {
                        "package": name,
                        "version": str(version),
                        "dependency": dep_name,
                        "constraint": constraint.text,
                    },
                    lits,
                )
                solver.add_clause(lits, step, category="dependency", owner=owner)

        ids = instance.vars_of[name]
        versions = package.versions
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                lits = [-ids[i], -ids[j]]
                step = solver.axiom(
                    "unique",
                    {
                        "package": name,
                        "versions": [str(versions[i]), str(versions[j])],
                    },
                    lits,
                )
                solver.add_clause(lits, step)

    return solver
