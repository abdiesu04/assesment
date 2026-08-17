"""Full refutation checker.

Every axiom is re-derived from the registry - the submitted proof only names the
registry fact it appeals to, and this checker recomputes the clause that fact
licenses. Every resolution step is recomputed from its parents. A proof is
accepted only when the conclusion's clause is empty, so claiming
``unsatisfiable`` without a genuine refutation cannot pass.
"""

from __future__ import annotations

import re

from .refdepsolve.semver import InvalidVersion, Version

__all__ = ["ProofError", "check_refutation", "MAX_STEPS", "MAX_LITERALS"]

MAX_STEPS = 200000
MAX_LITERALS = 3000000

_LITERAL_RE = re.compile(r"^(?P<sign>[+-])(?P<name>[a-z0-9-]+)@(?P<version>.+)$")
_PAIR_RE = re.compile(r"^(?P<name>[a-z0-9-]+)@(?P<version>.+)$")


class ProofError(Exception):
    pass


def _fail(step_id, message):
    if step_id is None:
        raise ProofError(message)
    raise ProofError("step %s: %s" % (step_id, message))


def _var(instance, name, version_text, step_id):
    package = instance.packages.get(name)
    if package is None:
        _fail(step_id, "unknown package %r" % (name,))
    try:
        version = Version.parse(version_text)
    except InvalidVersion:
        _fail(step_id, "malformed version %r" % (version_text,))
    var = instance.var_of.get((name, version))
    if var is None:
        _fail(step_id, "package %s has no version %s" % (name, version_text))
    return var


def _parse_clause(instance, raw, step_id):
    if not isinstance(raw, list):
        _fail(step_id, "clause must be an array")
    literals = set()
    for item in raw:
        if not isinstance(item, str):
            _fail(step_id, "literal must be a string")
        match = _LITERAL_RE.match(item)
        if match is None:
            _fail(step_id, "malformed literal %r" % (item,))
        var = _var(instance, match.group("name"), match.group("version"), step_id)
        literals.add(var if match.group("sign") == "+" else -var)
    return frozenset(literals)


def _required(step, key, step_id):
    if key not in step:
        _fail(step_id, "axiom is missing the %r field" % (key,))
    return step[key]


def _axiom_clause(instance, step, step_id):
    kind = step.get("kind")
    if kind == "root":
        name = _required(step, "dependency", step_id)
        text = _required(step, "constraint", step_id)
        constraint = instance.root_deps.get(name)
        if constraint is None:
            _fail(step_id, "the root does not depend on %r" % (name,))
        if constraint.text != text:
            _fail(
                step_id,
                "root dependency on %s is %r, not %r" % (name, constraint.text, text),
            )
        return frozenset(instance.matching_vars(name, constraint))

    if kind == "dependency":
        name = _required(step, "package", step_id)
        version_text = _required(step, "version", step_id)
        dep_name = _required(step, "dependency", step_id)
        text = _required(step, "constraint", step_id)
        owner = _var(instance, name, version_text, step_id)
        version = Version.parse(version_text)
        constraint = instance.packages[name].deps[version].get(dep_name)
        if constraint is None:
            _fail(step_id, "%s@%s does not depend on %r" % (name, version_text, dep_name))
        if constraint.text != text:
            _fail(
                step_id,
                "%s@%s depends on %s %r, not %r"
                % (name, version_text, dep_name, constraint.text, text),
            )
        return frozenset([-owner] + instance.matching_vars(dep_name, constraint))

    if kind == "unique":
        name = _required(step, "package", step_id)
        versions = _required(step, "versions", step_id)
        if not isinstance(versions, list) or len(versions) != 2:
            _fail(step_id, "'versions' must list exactly two versions")
        first = _var(instance, name, versions[0], step_id)
        second = _var(instance, name, versions[1], step_id)
        if first == second:
            _fail(step_id, "a uniqueness axiom needs two distinct versions")
        return frozenset([-first, -second])

    _fail(step_id, "unknown step kind %r" % (kind,))


def check_refutation(instance, proof):
    """Raise ProofError unless ``proof`` is a valid refutation of ``instance``."""
    if not isinstance(proof, dict):
        _fail(None, "proof must be an object")
    steps = proof.get("steps")
    if not isinstance(steps, list):
        _fail(None, "proof is missing the 'steps' array")
    if len(steps) > MAX_STEPS:
        _fail(None, "proof has %d steps, the limit is %d" % (len(steps), MAX_STEPS))
    conclusion = proof.get("conclusion")
    if not isinstance(conclusion, int) or isinstance(conclusion, bool):
        _fail(None, "proof is missing an integer 'conclusion'")
    if not 0 <= conclusion < len(steps):
        _fail(None, "'conclusion' is out of range")

    clauses = []
    total_literals = 0
    for position, step in enumerate(steps):
        if not isinstance(step, dict):
            _fail(position, "step must be an object")
        if step.get("id") != position:
            _fail(position, "step 'id' must equal its index")
        declared = _parse_clause(instance, step.get("clause"), position)
        total_literals += len(declared)
        if total_literals > MAX_LITERALS:
            _fail(position, "proof exceeds the literal budget")

        if step.get("kind") == "resolve":
            left = step.get("left")
            right = step.get("right")
            pivot_text = step.get("pivot")
            for label, value in (("left", left), ("right", right)):
                if not isinstance(value, int) or isinstance(value, bool):
                    _fail(position, "'%s' must be a step index" % (label,))
                if not 0 <= value < position:
                    _fail(position, "'%s' must reference an earlier step" % (label,))
            if not isinstance(pivot_text, str):
                _fail(position, "'pivot' must be a string")
            match = _PAIR_RE.match(pivot_text)
            if match is None:
                _fail(position, "malformed pivot %r" % (pivot_text,))
            pivot = _var(instance, match.group("name"), match.group("version"), position)
            if pivot not in clauses[left]:
                _fail(position, "the left parent does not contain +%s" % (pivot_text,))
            if -pivot not in clauses[right]:
                _fail(position, "the right parent does not contain -%s" % (pivot_text,))
            computed = (clauses[left] - {pivot}) | (clauses[right] - {-pivot})
        else:
            computed = _axiom_clause(instance, step, position)

        if computed != declared:
            _fail(
                position,
                "declared clause does not match the derived clause (%d vs %d literals)"
                % (len(declared), len(computed)),
            )
        clauses.append(declared)

    if clauses[conclusion]:
        _fail(conclusion, "the conclusion clause is not empty")
    return True
