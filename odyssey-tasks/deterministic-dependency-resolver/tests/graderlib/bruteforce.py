"""An independent, exhaustive canonical resolver used as ground truth.

This shares no machinery with the reference solver: it enumerates assignments
directly in canonical preference order (absence first, then descending version,
package names in ascending byte order) and returns the first complete assignment
that is valid and closure exact. That assignment is the canonical solution by
definition, so it pins the reference implementation down independently.

It is only tractable for the small hidden instances, which is exactly where it
is used.
"""

from __future__ import annotations

__all__ = ["ExhaustionBudgetExceeded", "canonical_bruteforce", "count_solutions"]


class ExhaustionBudgetExceeded(RuntimeError):
    pass


def _prepare(instance):
    names = instance.names
    index = {name: position for position, name in enumerate(names)}

    usable = {}
    for name in names:
        package = instance.packages[name]
        for version in package.versions:
            impossible = False
            for dep_name, constraint in package.deps[version].items():
                target = instance.packages.get(dep_name)
                if target is None:
                    impossible = True
                    break
                if not any(constraint.matches(other) for other in target.versions):
                    impossible = True
                    break
            usable[(name, version)] = not impossible

    values = []
    for name in names:
        package = instance.packages[name]
        options = [None]
        for version in reversed(package.versions):
            if usable[(name, version)]:
                options.append(version)
        values.append(options)

    forward = []
    reverse = [[] for _ in names]
    for name in names:
        package = instance.packages[name]
        table = {}
        for version in package.versions:
            edges = []
            for dep_name, constraint in package.deps[version].items():
                if dep_name in index:
                    edges.append((index[dep_name], constraint))
            table[version] = edges
            for position, constraint in edges:
                reverse[position].append((index[name], version, constraint))
        forward.append(table)

    return names, index, values, forward, reverse


def _search(instance, node_budget, stop_after):
    """Enumerate solutions in canonical preference order, newest first.

    Returns the list of the first ``stop_after`` solutions found. The head of that
    list is the canonical solution; the length tells you whether the instance has
    a choice to get wrong.
    """
    names, index, values, forward, reverse = _prepare(instance)
    count = len(names)
    assignment = [None] * count
    root_deps = {index[name]: constraint
                 for name, constraint in instance.root_deps.items()
                 if name in index}
    root_missing = [name for name in instance.root_deps if name not in index]
    if root_missing:
        return []

    visited = [0]
    found = []

    def consistent(position, value):
        constraint = root_deps.get(position)
        if constraint is not None and (value is None or not constraint.matches(value)):
            return False
        for owner, owner_version, dep_constraint in reverse[position]:
            if owner > position:
                continue
            if owner == position:
                if value != owner_version:
                    continue
            elif assignment[owner] != owner_version:
                continue
            if value is None or not dep_constraint.matches(value):
                return False
        if value is not None:
            for target, dep_constraint in forward[position][value]:
                if target > position:
                    continue
                other = value if target == position else assignment[target]
                if other is None or not dep_constraint.matches(other):
                    return False
        return True

    def closure_exact():
        reachable = set()
        stack = []
        for name, constraint in instance.root_deps.items():
            position = index[name]
            if assignment[position] is not None and position not in reachable:
                reachable.add(position)
                stack.append(position)
        while stack:
            position = stack.pop()
            for target, _ in forward[position][assignment[position]]:
                if assignment[target] is not None and target not in reachable:
                    reachable.add(target)
                    stack.append(target)
        selected = {p for p in range(count) if assignment[p] is not None}
        return reachable == selected

    def descend(position):
        visited[0] += 1
        if visited[0] > node_budget:
            raise ExhaustionBudgetExceeded("instance is too large to enumerate")
        if position == count:
            if not closure_exact():
                return False
            found.append(
                {
                    names[slot]: str(assignment[slot])
                    for slot in range(count)
                    if assignment[slot] is not None
                }
            )
            return len(found) >= stop_after
        for value in values[position]:
            if not consistent(position, value):
                continue
            assignment[position] = value
            if descend(position + 1):
                return True
            assignment[position] = None
        return False

    descend(0)
    return found


def canonical_bruteforce(instance, node_budget=3000000):
    solutions = _search(instance, node_budget, 1)
    if not solutions:
        return "unsatisfiable", None
    return "ok", solutions[0]


def count_solutions(instance, limit=2, node_budget=3000000):
    """How many solutions exist, capped at ``limit``."""
    return len(_search(instance, node_budget, limit))


def canonical_and_choice(instance, node_budget=3000000, limit=2):
    """The canonical answer plus how many solutions exist, capped at ``limit``.

    The count matters when selecting graded instances: an instance with a single
    solution cannot tell a resolver that returns *the* canonical solution apart
    from one that returns any valid solution it stumbles on.
    """
    solutions = _search(instance, node_budget, limit)
    if not solutions:
        return "unsatisfiable", None, 0
    return "ok", solutions[0], len(solutions)
