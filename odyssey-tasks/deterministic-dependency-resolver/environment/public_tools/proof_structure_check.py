#!/usr/bin/env python3
"""Replay the resolution steps of a refutation.

    python3 public_tools/proof_structure_check.py PROOF.json
    python3 -m depsolve solve INSTANCE.json | python3 public_tools/proof_structure_check.py -

This checks the half of section 7 that does not need the registry: step ids and
ordering, that every `resolve` step really follows from its two parents by the
resolution rule, that the clause each step declares is the clause it derives, and
that the conclusion is the empty clause.

It deliberately does *not* re-derive axiom clauses from a registry. The graded
checker does exactly that, using the matching rules of section 3, so a proof that
passes here can still be rejected there if an axiom cites a dependency the
registry does not declare or expands a constraint incorrectly. Structure first,
then check your axioms against the instance yourself.
"""

import json
import re
import sys

LITERAL = re.compile(r"^(?P<sign>[+-])(?P<name>[a-z0-9-]+)@(?P<version>.+)$")
PAIR = re.compile(r"^(?P<name>[a-z0-9-]+)@(?P<version>.+)$")
AXIOM_FIELDS = {
    "root": ("dependency", "constraint"),
    "dependency": ("package", "version", "dependency", "constraint"),
    "unique": ("package", "versions"),
}


class Rejected(Exception):
    pass


def parse_clause(raw, step_id):
    if not isinstance(raw, list):
        raise Rejected("step %s: 'clause' must be an array" % (step_id,))
    literals = set()
    for item in raw:
        if not isinstance(item, str) or not LITERAL.match(item):
            raise Rejected("step %s: malformed literal %r" % (step_id, item))
        literals.add(item)
    for item in literals:
        if ("-" + item[1:]) in literals and item.startswith("+"):
            # A tautology is sound but never useful; flag it as a smell.
            sys.stderr.write(
                "note: step %s contains both polarities of %s\n" % (step_id, item[1:])
            )
    return frozenset(literals)


def check(proof):
    if not isinstance(proof, dict):
        raise Rejected("the proof must be a JSON object")
    steps = proof.get("steps")
    if not isinstance(steps, list) or not steps:
        raise Rejected("'steps' must be a non-empty array")
    conclusion = proof.get("conclusion")
    if not isinstance(conclusion, int) or isinstance(conclusion, bool):
        raise Rejected("'conclusion' must be an integer")
    if not 0 <= conclusion < len(steps):
        raise Rejected("'conclusion' is out of range")

    clauses = []
    axioms = 0
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise Rejected("step %d is not an object" % (index,))
        if step.get("id") != index:
            raise Rejected("step %d: 'id' must equal the array index" % (index,))
        declared = parse_clause(step.get("clause"), index)
        kind = step.get("kind")
        if kind == "resolve":
            left, right = step.get("left"), step.get("right")
            pivot = step.get("pivot")
            for label, value in (("left", left), ("right", right)):
                if not isinstance(value, int) or isinstance(value, bool):
                    raise Rejected("step %d: '%s' must be an integer" % (index, label))
                if not 0 <= value < index:
                    raise Rejected(
                        "step %d: '%s' must name an earlier step" % (index, label)
                    )
            if not isinstance(pivot, str) or not PAIR.match(pivot):
                raise Rejected("step %d: malformed 'pivot' %r" % (index, pivot))
            if ("+" + pivot) not in clauses[left]:
                raise Rejected("step %d: step %d does not contain +%s"
                               % (index, left, pivot))
            if ("-" + pivot) not in clauses[right]:
                raise Rejected("step %d: step %d does not contain -%s"
                               % (index, right, pivot))
            derived = (clauses[left] - {"+" + pivot}) | (clauses[right] - {"-" + pivot})
            if derived != declared:
                raise Rejected(
                    "step %d: declared %d literals, resolution derives %d"
                    % (index, len(declared), len(derived))
                )
        elif kind in AXIOM_FIELDS:
            axioms += 1
            for field in AXIOM_FIELDS[kind]:
                if field not in step:
                    raise Rejected("step %d: %s axiom needs %r" % (index, kind, field))
            if kind == "unique":
                versions = step["versions"]
                if not isinstance(versions, list) or len(versions) != 2:
                    raise Rejected("step %d: 'versions' must hold exactly two" % (index,))
                if versions[0] == versions[1]:
                    raise Rejected("step %d: the two versions must differ" % (index,))
                expected = {"-%s@%s" % (step["package"], text) for text in versions}
                if declared != frozenset(expected):
                    raise Rejected(
                        "step %d: a unique axiom's clause must be exactly its two "
                        "negative literals" % (index,)
                    )
        else:
            raise Rejected("step %d: unknown kind %r" % (index, kind))
        clauses.append(declared)

    if clauses[conclusion]:
        raise Rejected(
            "the conclusion (step %d) has %d literals; a refutation must conclude with "
            "the empty clause" % (conclusion, len(clauses[conclusion]))
        )
    return len(steps), axioms


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    text = sys.stdin.read() if argv[1] == "-" else open(argv[1], encoding="utf-8").read()
    document = json.loads(text)
    proof = document.get("proof", document) if isinstance(document, dict) else document
    try:
        total, axioms = check(proof)
    except Rejected as exc:
        print("REJECTED: %s" % (exc,))
        return 1
    print("structure ok: %d steps (%d axioms, %d resolutions)"
          % (total, axioms, total - axioms))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
