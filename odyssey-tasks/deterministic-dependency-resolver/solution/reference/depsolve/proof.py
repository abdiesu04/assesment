"""Serialisation of a resolution refutation (SPEC.md section 7)."""

from __future__ import annotations

__all__ = ["emit_refutation"]


def _literal(instance, lit):
    name, version = instance.pair_of[abs(lit)]
    return "%s%s@%s" % ("+" if lit > 0 else "-", name, version)


def _clause(instance, lits):
    decorated = []
    for lit in lits:
        name, version = instance.pair_of[abs(lit)]
        decorated.append(((name, str(version), lit > 0), _literal(instance, lit)))
    decorated.sort(key=lambda item: item[0])
    return [text for _, text in decorated]


def emit_refutation(instance, solver, conclusion):
    """Collect the steps the conclusion depends on and renumber them densely."""
    if conclusion is None:
        raise AssertionError("refutation requested but proof logging was disabled")

    needed = set()
    stack = [conclusion]
    while stack:
        step_id = stack.pop()
        if step_id in needed:
            continue
        needed.add(step_id)
        for parent in solver.steps[step_id]["parents"]:
            if parent not in needed:
                stack.append(parent)

    ordered = sorted(needed)
    remap = {step_id: index for index, step_id in enumerate(ordered)}

    steps = []
    for step_id in ordered:
        step = solver.steps[step_id]
        entry = {
            "id": remap[step_id],
            "kind": step["kind"],
            "clause": _clause(instance, step["clause"]),
        }
        if step["kind"] == "resolve":
            left, right = step["parents"]
            name, version = instance.pair_of[step["pivot"]]
            entry["left"] = remap[left]
            entry["right"] = remap[right]
            entry["pivot"] = "%s@%s" % (name, version)
        else:
            entry.update(step["params"])
        steps.append(entry)

    return {"steps": steps, "conclusion": remap[conclusion]}
