"""The ``match`` subcommand: pure version and constraint semantics queries."""

from __future__ import annotations

from .constraints import InvalidConstraint, parse_constraint
from .semver import InvalidVersion, Version

__all__ = ["answer_all"]


def _answer(query):
    identifier = query.get("id")
    kind = query.get("kind")
    if kind == "version_valid":
        try:
            Version.parse(query["input"])
        except InvalidVersion:
            return {"id": identifier, "ok": False}
        return {"id": identifier, "ok": True}
    if kind == "constraint_valid":
        try:
            parse_constraint(query["input"])
        except (InvalidConstraint, InvalidVersion):
            return {"id": identifier, "ok": False}
        return {"id": identifier, "ok": True}
    if kind == "compare":
        left = Version.parse(query["left"])
        right = Version.parse(query["right"])
        if left < right:
            result = -1
        elif left > right:
            result = 1
        else:
            result = 0
        return {"id": identifier, "result": result}
    if kind == "matches":
        constraint = parse_constraint(query["constraint"])
        return {
            "id": identifier,
            "matches": constraint.matches(Version.parse(query["version"])),
        }
    if kind == "filter":
        constraint = parse_constraint(query["constraint"])
        kept = [
            text for text in query["versions"] if constraint.matches(Version.parse(text))
        ]
        return {"id": identifier, "versions": kept}
    if kind == "sort":
        parsed = [(Version.parse(text), text) for text in query["versions"]]
        parsed.sort(key=lambda item: item[0])
        return {"id": identifier, "versions": [text for _, text in parsed]}
    raise ValueError("unknown query kind: %r" % (kind,))


def answer_all(document):
    if not isinstance(document, dict) or not isinstance(document.get("queries"), list):
        raise ValueError("query document must be an object with a 'queries' array")
    return [_answer(query) for query in document["queries"]]
