"""Instance model: registry validation and the variable universe."""

from __future__ import annotations

import re

from .constraints import Constraint, InvalidConstraint, parse_constraint
from .semver import InvalidVersion, Version

__all__ = ["InvalidInstance", "Package", "Instance", "load_instance"]

_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")


class InvalidInstance(ValueError):
    """Raised when an instance document violates the schema of SPEC.md section 4."""


def _check_name(name, what):
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise InvalidInstance("%s is not a valid package name: %r" % (what, name))
    if name == "root":
        raise InvalidInstance("'root' is a reserved package name")


def _parse_dependencies(raw, what):
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise InvalidInstance("%s dependencies must be an object" % (what,))
    deps = {}
    for name, text in raw.items():
        _check_name(name, "%s dependency" % (what,))
        try:
            constraint = parse_constraint(text)
        except InvalidConstraint as exc:
            raise InvalidInstance("%s dependency on %s: %s" % (what, name, exc))
        deps[name] = constraint
    return deps


class Package:
    """A package with its versions in ascending precedence order."""

    __slots__ = ("name", "versions", "deps")

    def __init__(self, name, versions, deps):
        self.name = name
        self.versions = versions
        self.deps = deps

    def dependencies(self, version):
        return self.deps[version]


class Instance:
    """A validated resolution instance plus the boolean variable universe."""

    __slots__ = (
        "root_deps",
        "packages",
        "names",
        "var_of",
        "pair_of",
        "vars_of",
        "num_vars",
    )

    def __init__(self, root_deps, packages):
        self.root_deps = root_deps
        self.packages = packages
        self.names = sorted(packages)
        self.var_of = {}
        self.pair_of = [None]
        self.vars_of = {}
        next_var = 1
        for name in self.names:
            ids = []
            for version in packages[name].versions:
                self.var_of[(name, version)] = next_var
                self.pair_of.append((name, version))
                ids.append(next_var)
                next_var += 1
            self.vars_of[name] = ids
        self.num_vars = next_var - 1

    def matching_vars(self, name, constraint):
        """Variables of ``name`` whose version matches ``constraint``, ascending."""
        package = self.packages.get(name)
        if package is None:
            return []
        ids = self.vars_of[name]
        return [
            var
            for var, version in zip(ids, package.versions)
            if constraint.matches(version)
        ]


def load_instance(document):
    if not isinstance(document, dict):
        raise InvalidInstance("instance must be a JSON object")
    root = document.get("root")
    if root is None:
        raise InvalidInstance("instance is missing the 'root' object")
    if not isinstance(root, dict):
        raise InvalidInstance("'root' must be an object")
    raw_packages = document.get("packages")
    if raw_packages is None:
        raise InvalidInstance("instance is missing the 'packages' object")
    if not isinstance(raw_packages, dict):
        raise InvalidInstance("'packages' must be an object")

    packages = {}
    for name, raw_versions in raw_packages.items():
        _check_name(name, "package")
        if not isinstance(raw_versions, dict):
            raise InvalidInstance("versions of %s must be an object" % (name,))
        parsed = []
        for version_text, raw_deps in raw_versions.items():
            try:
                version = Version.parse(version_text)
            except InvalidVersion as exc:
                raise InvalidInstance("package %s: %s" % (name, exc))
            deps = _parse_dependencies(raw_deps, "%s@%s" % (name, version_text))
            parsed.append((version, deps))
        parsed.sort(key=lambda item: item[0])
        versions = [version for version, _ in parsed]
        if len(set(versions)) != len(versions):
            raise InvalidInstance("package %s declares a duplicate version" % (name,))
        packages[name] = Package(
            name, versions, {version: deps for version, deps in parsed}
        )

    root_deps = _parse_dependencies(root.get("dependencies"), "root")
    return Instance(root_deps, packages)
