"""Version grammar and precedence.

Implements the version rules of /app/SPEC.md section 2: a strict
``MAJOR.MINOR.PATCH[-PRERELEASE]`` grammar with semver-2.0.0 precedence and no
build metadata.
"""

from __future__ import annotations

import re

__all__ = ["InvalidVersion", "Version", "parse_version", "compare_versions"]


class InvalidVersion(ValueError):
    """Raised when a string is not a well-formed version."""


_VERSION_RE = re.compile(
    r"^(?P<major>0|[1-9][0-9]*)"
    r"\.(?P<minor>0|[1-9][0-9]*)"
    r"\.(?P<patch>0|[1-9][0-9]*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
_DIGITS_RE = re.compile(r"^[0-9]+$")


def _prerelease_key(identifiers):
    key = []
    for ident in identifiers:
        if _DIGITS_RE.match(ident):
            key.append((0, int(ident), ""))
        else:
            key.append((1, 0, ident))
    return tuple(key)


class Version:
    """An immutable, totally ordered version."""

    __slots__ = ("major", "minor", "patch", "pre", "_key", "_text")

    def __init__(self, major, minor, patch, pre=(), text=None):
        self.major = major
        self.minor = minor
        self.patch = patch
        self.pre = tuple(pre)
        self._key = (
            major,
            minor,
            patch,
            0 if self.pre else 1,
            _prerelease_key(self.pre),
        )
        if text is None:
            text = "%d.%d.%d" % (major, minor, patch)
            if self.pre:
                text += "-" + ".".join(self.pre)
        self._text = text

    @classmethod
    def parse(cls, text):
        if not isinstance(text, str):
            raise InvalidVersion("version must be a string, got %r" % (type(text).__name__,))
        match = _VERSION_RE.match(text)
        if match is None:
            raise InvalidVersion("malformed version: %r" % (text,))
        pre_text = match.group("pre")
        identifiers = tuple(pre_text.split(".")) if pre_text is not None else ()
        for ident in identifiers:
            if _DIGITS_RE.match(ident) and len(ident) > 1 and ident[0] == "0":
                raise InvalidVersion(
                    "numeric prerelease identifier has a leading zero: %r" % (text,)
                )
        return cls(
            int(match.group("major")),
            int(match.group("minor")),
            int(match.group("patch")),
            identifiers,
            text,
        )

    @property
    def core(self):
        return (self.major, self.minor, self.patch)

    @property
    def is_prerelease(self):
        return bool(self.pre)

    def __str__(self):
        return self._text

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Version(%r)" % (self._text,)

    def __hash__(self):
        return hash(self._key)

    def __eq__(self, other):
        return isinstance(other, Version) and self._key == other._key

    def __ne__(self, other):
        return not self.__eq__(other)

    def __lt__(self, other):
        return self._key < other._key

    def __le__(self, other):
        return self._key <= other._key

    def __gt__(self, other):
        return self._key > other._key

    def __ge__(self, other):
        return self._key >= other._key


def parse_version(text):
    return Version.parse(text)


def compare_versions(left, right):
    """Return -1, 0 or 1 for the precedence of two version strings."""
    a = Version.parse(left)
    b = Version.parse(right)
    if a < b:
        return -1
    if a > b:
        return 1
    return 0
