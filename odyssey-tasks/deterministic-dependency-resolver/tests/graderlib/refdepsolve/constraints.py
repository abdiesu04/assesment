"""Constraint grammar and matching.

Implements /app/SPEC.md section 3: unions of intersections of comparators, the
caret/tilde expansions, and the prerelease gate (a prerelease candidate is only
matched by an intersection that names a prerelease sharing its core triple).
"""

from __future__ import annotations

import re

from .semver import InvalidVersion, Version

__all__ = [
    "InvalidConstraint",
    "Comparator",
    "Intersection",
    "Constraint",
    "parse_constraint",
    "matches",
]


class InvalidConstraint(ValueError):
    """Raised when a string is not a well-formed constraint."""


_TERM_RE = re.compile(r"^(?P<op>>=|<=|>|<|=|\^|~)?\s*(?P<version>[^\s]+)$")
_PRIMITIVE_OPS = (">=", ">", "<=", "<", "=")


class Comparator:
    """A primitive comparator: an operator in {>=, >, <=, <, =} plus a bound."""

    __slots__ = ("op", "version")

    def __init__(self, op, version):
        assert op in _PRIMITIVE_OPS, op
        self.op = op
        self.version = version

    def holds(self, candidate):
        """The base predicate, evaluated on the total version order."""
        op = self.op
        bound = self.version
        if op == ">=":
            return candidate >= bound
        if op == ">":
            return candidate > bound
        if op == "<=":
            return candidate <= bound
        if op == "<":
            return candidate < bound
        return candidate == bound

    def __str__(self):
        return "%s%s" % (self.op, self.version)

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Comparator(%r)" % (str(self),)


class Intersection:
    """A comma-separated group of comparators. An empty group is ``*``."""

    __slots__ = ("comparators",)

    def __init__(self, comparators):
        self.comparators = tuple(comparators)

    def matches(self, candidate):
        for comparator in self.comparators:
            if not comparator.holds(candidate):
                return False
        if candidate.is_prerelease:
            core = candidate.core
            for comparator in self.comparators:
                bound = comparator.version
                if bound.is_prerelease and bound.core == core:
                    return True
            return False
        return True

    def __str__(self):
        if not self.comparators:
            return "*"
        return ", ".join(str(c) for c in self.comparators)


class Constraint:
    """A ``||``-separated union of intersections."""

    __slots__ = ("intersections", "text")

    def __init__(self, intersections, text):
        self.intersections = tuple(intersections)
        self.text = text

    @classmethod
    def parse(cls, text):
        return _parse_constraint(text)

    def matches(self, candidate):
        for intersection in self.intersections:
            if intersection.matches(candidate):
                return True
        return False

    def filter(self, candidates):
        return [c for c in candidates if self.matches(c)]

    def __str__(self):
        return self.text

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Constraint(%r)" % (self.text,)


def _next_release(major, minor, patch):
    return Version(major, minor, patch)


def _expand_term(term):
    """Expand one textual term into a list of primitive comparators."""
    term = term.strip()
    if not term:
        raise InvalidConstraint("empty comparator")
    if term == "*":
        return []
    match = _TERM_RE.match(term)
    if match is None:
        raise InvalidConstraint("malformed comparator: %r" % (term,))
    op = match.group("op") or "="
    try:
        bound = Version.parse(match.group("version"))
    except InvalidVersion as exc:
        raise InvalidConstraint(str(exc))
    if op == "^":
        if bound.major > 0:
            upper = _next_release(bound.major + 1, 0, 0)
        elif bound.minor > 0:
            upper = _next_release(0, bound.minor + 1, 0)
        else:
            upper = _next_release(0, 0, bound.patch + 1)
        return [Comparator(">=", bound), Comparator("<", upper)]
    if op == "~":
        upper = _next_release(bound.major, bound.minor + 1, 0)
        return [Comparator(">=", bound), Comparator("<", upper)]
    return [Comparator(op, bound)]


def _parse_constraint(text):
    if not isinstance(text, str):
        raise InvalidConstraint("constraint must be a string")
    if "|" in text and "||" not in text:
        raise InvalidConstraint("single | is not a union operator: %r" % (text,))
    stripped = text.strip()
    if not stripped:
        raise InvalidConstraint("empty constraint")
    intersections = []
    for part in stripped.split("||"):
        part = part.strip()
        if not part:
            raise InvalidConstraint("empty union branch in %r" % (text,))
        comparators = []
        for term in part.split(","):
            comparators.extend(_expand_term(term))
        intersections.append(Intersection(comparators))
    return Constraint(intersections, stripped)


def parse_constraint(text):
    return _parse_constraint(text)


def matches(constraint_text, version_text):
    return _parse_constraint(constraint_text).matches(Version.parse(version_text))
