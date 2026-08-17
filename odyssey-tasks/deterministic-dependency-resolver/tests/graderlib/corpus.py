"""Hand-built probes for the rules that generated instances only hit by luck.

Every expectation in this file was written from SPEC.md by hand and is asserted
against the reference implementation during authoring, so the spec, the
reference and these tables are pinned to each other. The generated corpora
supply volume; this file supplies intent.
"""

from __future__ import annotations

__all__ = ["CURATED_INSTANCES", "CURATED_QUERIES"]


def _instance(root, packages):
    return {"root": {"dependencies": root}, "packages": packages}


CURATED_INSTANCES = [
    # Absence is preferred over a newer version of an alphabetically later
    # package, so the older zephyr-log wins.
    (
        "absence-beats-newer",
        _instance(
            {"zephyr-log": "^1.0.0"},
            {
                "zephyr-log": {"1.0.0": {}, "1.1.0": {"alpha-core": "^1.0.0"}},
                "alpha-core": {"1.0.0": {}},
            },
        ),
        ("ok", {"zephyr-log": "1.0.0"}),
    ),
    # ... but when the package cannot be avoided, the highest version wins.
    (
        "absence-infeasible",
        _instance(
            {"zephyr-log": "^1.1.0"},
            {
                "zephyr-log": {"1.0.0": {}, "1.1.0": {"alpha-core": "^1.0.0"}},
                "alpha-core": {"1.0.0": {}, "1.2.0": {}},
            },
        ),
        ("ok", {"alpha-core": "1.2.0", "zephyr-log": "1.1.0"}),
    ),
    # An earlier name's newest version is worth an older version of a later name.
    (
        "alphabetical-tension",
        _instance(
            {"amber-lib": "^1.0.0", "zenith-app": "^1.0.0"},
            {
                "amber-lib": {"1.0.0": {}, "1.1.0": {}},
                "zenith-app": {
                    "1.0.0": {"amber-lib": "=1.1.0"},
                    "1.1.0": {"amber-lib": "=1.0.0"},
                },
            },
        ),
        ("ok", {"amber-lib": "1.1.0", "zenith-app": "1.0.0"}),
    ),
    # A release-only bound never admits a prerelease.
    (
        "prerelease-gated-out",
        _instance(
            {"harbor-net": ">=1.0.0"},
            {"harbor-net": {"1.0.0": {}, "2.0.0-rc.1": {}}},
        ),
        ("ok", {"harbor-net": "1.0.0"}),
    ),
    # The prerelease named in the intersection has a different core, so
    # 2.0.0-rc.1 stays gated out even though it is inside the range.
    (
        "prerelease-wrong-core",
        _instance(
            {"harbor-net": ">=1.0.0, <3.0.0-rc.2"},
            {"harbor-net": {"1.0.0": {}, "2.0.0-rc.1": {}}},
        ),
        ("ok", {"harbor-net": "1.0.0"}),
    ),
    # Naming a prerelease of the same core opens every prerelease of that core.
    (
        "prerelease-opened",
        _instance(
            {"harbor-net": "^2.0.0-rc.1"},
            {
                "harbor-net": {
                    "2.0.0-rc.1": {},
                    "2.0.0-rc.2": {},
                    "2.0.0": {},
                    "2.1.0": {},
                }
            },
        ),
        ("ok", {"harbor-net": "2.1.0"}),
    ),
    # '*' matches every release and no prerelease at all.
    (
        "star-excludes-prerelease",
        _instance({"pebble-io": "*"}, {"pebble-io": {"1.0.0-rc.1": {}}}),
        ("unsatisfiable", None),
    ),
    (
        "caret-zero-minor",
        _instance(
            {"tundra-fmt": "^0.2.3"},
            {"tundra-fmt": {"0.2.3": {}, "0.2.9": {}, "0.3.0": {}}},
        ),
        ("ok", {"tundra-fmt": "0.2.9"}),
    ),
    (
        "caret-zero-zero",
        _instance(
            {"tundra-fmt": "^0.0.3"},
            {"tundra-fmt": {"0.0.3": {}, "0.0.4": {}, "0.1.0": {}}},
        ),
        ("ok", {"tundra-fmt": "0.0.3"}),
    ),
    (
        "tilde-bound",
        _instance(
            {"quartz-time": "~1.2.3"},
            {"quartz-time": {"1.2.3": {}, "1.2.99": {}, "1.3.0": {}}},
        ),
        ("ok", {"quartz-time": "1.2.99"}),
    ),
    (
        "union-picks-highest-branch",
        _instance(
            {"marble-json": "^1.0.0 || =3.0.0"},
            {"marble-json": {"1.5.0": {}, "2.0.0": {}, "3.0.0": {}}},
        ),
        ("ok", {"marble-json": "3.0.0"}),
    ),
    # A dependency on a package that is not in the registry makes that version
    # unusable, but the package itself can still resolve.
    (
        "unknown-dependency-skipped",
        _instance(
            {"ember-http": "^1.0.0"},
            {
                "ember-http": {"1.0.0": {}, "1.1.0": {"ghost-pkg": "^1.0.0"}},
                "willow-io": {"1.0.0": {}},
            },
        ),
        ("ok", {"ember-http": "1.0.0"}),
    ),
    (
        "unknown-dependency-fatal",
        _instance(
            {"ember-http": "^1.0.0"},
            {"ember-http": {"1.0.0": {"ghost-pkg": "^1.0.0"}}},
        ),
        ("unsatisfiable", None),
    ),
    # The answer is the closure of the root, never a superset of it.
    (
        "closure-is-exact",
        _instance(
            {"cobalt-core": "^1.0.0"},
            {
                "cobalt-core": {"1.0.0": {}},
                "bright-extra": {"1.0.0": {}, "2.0.0": {}},
            },
        ),
        ("ok", {"cobalt-core": "1.0.0"}),
    ),
    (
        "diamond-conflict",
        _instance(
            {"nimbus-app": "^1.0.0", "onyx-tool": "^1.0.0"},
            {
                "nimbus-app": {"1.0.0": {"sable-shared": "^1.0.0"}},
                "onyx-tool": {"1.0.0": {"sable-shared": "^2.0.0"}},
                "sable-shared": {"1.0.0": {}, "1.5.0": {}, "2.0.0": {}},
            },
        ),
        ("unsatisfiable", None),
    ),
    # Backtracking: the newest nimbus-app cannot be used, and neither can the
    # newest sable-shared, but a lower pair works.
    (
        "backtrack-to-older-pair",
        _instance(
            {"nimbus-app": "^1.0.0"},
            {
                "nimbus-app": {
                    "1.0.0": {"sable-shared": "^1.0.0"},
                    "1.1.0": {"sable-shared": "^9.0.0"},
                },
                "sable-shared": {"1.0.0": {}, "1.4.0": {}},
            },
        ),
        ("ok", {"nimbus-app": "1.0.0", "sable-shared": "1.4.0"}),
    ),
    # A package may depend on itself; the constraint must hold for the version
    # that is actually selected.
    (
        "self-dependency",
        _instance(
            {"indigo-sync": "^1.0.0"},
            {
                "indigo-sync": {
                    "1.0.0": {"indigo-sync": "^1.0.0"},
                    "1.1.0": {"indigo-sync": "=1.0.0"},
                }
            },
        ),
        ("ok", {"indigo-sync": "1.0.0"}),
    ),
    # An empty root closes out immediately.
    ("empty-root", _instance({}, {"lumen-text": {"1.0.0": {}}}), ("ok", {})),
    # A cycle is fine as long as the selected versions agree.
    (
        "cycle",
        _instance(
            {"granite-a": "^1.0.0"},
            {
                "granite-a": {"1.0.0": {"granite-b": "^1.0.0"}},
                "granite-b": {"1.0.0": {"granite-a": "^1.0.0"}, "1.1.0": {"granite-a": "=9.0.0"}},
            },
        ),
        ("ok", {"granite-a": "1.0.0", "granite-b": "1.0.0"}),
    ),
    # Every version of the shared package is excluded by one side or the other.
    (
        "exhaustive-exclusion",
        _instance(
            {"kestrel-cli": "*"},
            {
                "kestrel-cli": {
                    "1.0.0": {"verdant-core": "<1.0.0"},
                    "1.1.0": {"verdant-core": ">3.0.0"},
                    "1.2.0": {"verdant-core": "=2.5.0"},
                },
                "verdant-core": {"1.0.0": {}, "2.0.0": {}, "3.0.0": {}},
            },
        ),
        ("unsatisfiable", None),
    ),
]


CURATED_QUERIES = [
    # ---------------------------------------------------------- version grammar
    ({"kind": "version_valid", "input": "1.2.3"}, {"ok": True}),
    ({"kind": "version_valid", "input": "0.0.0"}, {"ok": True}),
    ({"kind": "version_valid", "input": "1.2"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.2.3.4"}, {"ok": False}),
    ({"kind": "version_valid", "input": "01.2.3"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.02.3"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.2.3+build.5"}, {"ok": False}),
    ({"kind": "version_valid", "input": "v1.2.3"}, {"ok": False}),
    ({"kind": "version_valid", "input": " 1.2.3"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.2.3-"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.2.3-alpha..1"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.2.3-01"}, {"ok": False}),
    ({"kind": "version_valid", "input": "1.2.3-0"}, {"ok": True}),
    ({"kind": "version_valid", "input": "1.2.3-0A"}, {"ok": True}),
    ({"kind": "version_valid", "input": "1.2.3-alpha.beta-9"}, {"ok": True}),
    ({"kind": "version_valid", "input": "1.2.3-RC.1"}, {"ok": True}),
    ({"kind": "version_valid", "input": "1.2.3-rc.1.2.3"}, {"ok": True}),
    ({"kind": "version_valid", "input": "10.20.30"}, {"ok": True}),
    # -------------------------------------------------------------- precedence
    ({"kind": "compare", "left": "1.0.0", "right": "1.0.0"}, {"result": 0}),
    ({"kind": "compare", "left": "1.0.10", "right": "1.0.9"}, {"result": 1}),
    ({"kind": "compare", "left": "1.0.0", "right": "1.0.0-rc.1"}, {"result": 1}),
    ({"kind": "compare", "left": "1.0.0-alpha", "right": "1.0.0-alpha.1"}, {"result": -1}),
    ({"kind": "compare", "left": "1.0.0-alpha.1", "right": "1.0.0-alpha.beta"}, {"result": -1}),
    ({"kind": "compare", "left": "1.0.0-beta.2", "right": "1.0.0-beta.11"}, {"result": -1}),
    ({"kind": "compare", "left": "1.0.0-rc.1", "right": "1.0.0-rc.1"}, {"result": 0}),
    ({"kind": "compare", "left": "1.0.0-Alpha", "right": "1.0.0-alpha"}, {"result": -1}),
    ({"kind": "compare", "left": "0.9.99", "right": "1.0.0-0"}, {"result": -1}),
    # ------------------------------------------------------ constraint grammar
    ({"kind": "constraint_valid", "input": "^1.2.3"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": "*"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": "1.2.3"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": ">= 1.2.3"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": ">=1.0.0, <2.0.0"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": "^1.0.0 || ^2.0.0"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": "*, >=1.0.0"}, {"ok": True}),
    ({"kind": "constraint_valid", "input": ">=1.2"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "^1"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "1.x"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "~>1.2.3"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "!=1.0.0"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "==1.0.0"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "1.2.3 - 2.0.0"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": ">=1.0.0 <2.0.0"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "^1.0.0 | ^2.0.0"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": ""}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "   "}, {"ok": False}),
    ({"kind": "constraint_valid", "input": ">=1.0.0,"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "^1.0.0 ||"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "^01.0.0"}, {"ok": False}),
    ({"kind": "constraint_valid", "input": "latest"}, {"ok": False}),
    # ---------------------------------------------------------------- matching
    ({"kind": "matches", "constraint": "^1.2.3", "version": "1.9.0"}, {"matches": True}),
    ({"kind": "matches", "constraint": "^1.2.3", "version": "2.0.0"}, {"matches": False}),
    ({"kind": "matches", "constraint": "^1.2.3", "version": "1.2.2"}, {"matches": False}),
    ({"kind": "matches", "constraint": "^0.2.3", "version": "0.2.9"}, {"matches": True}),
    ({"kind": "matches", "constraint": "^0.2.3", "version": "0.3.0"}, {"matches": False}),
    ({"kind": "matches", "constraint": "^0.0.3", "version": "0.0.4"}, {"matches": False}),
    ({"kind": "matches", "constraint": "~1.2.3", "version": "1.2.99"}, {"matches": True}),
    ({"kind": "matches", "constraint": "~1.2.3", "version": "1.3.0"}, {"matches": False}),
    ({"kind": "matches", "constraint": "*", "version": "9.9.9"}, {"matches": True}),
    ({"kind": "matches", "constraint": "*", "version": "1.0.0-rc.1"}, {"matches": False}),
    ({"kind": "matches", "constraint": ">=1.0.0", "version": "2.0.0-rc.1"}, {"matches": False}),
    ({"kind": "matches", "constraint": "<2.0.0", "version": "2.0.0-rc.1"}, {"matches": False}),
    ({"kind": "matches", "constraint": ">=1.0.0-rc.1", "version": "1.0.0-rc.2"}, {"matches": True}),
    ({"kind": "matches", "constraint": ">=1.0.0-rc.1", "version": "1.0.0"}, {"matches": True}),
    ({"kind": "matches", "constraint": ">=1.0.0-rc.1", "version": "1.1.0-rc.1"}, {"matches": False}),
    ({"kind": "matches", "constraint": "^2.0.0-rc.1", "version": "2.0.0-rc.2"}, {"matches": True}),
    ({"kind": "matches", "constraint": "^2.0.0-rc.1", "version": "2.1.0"}, {"matches": True}),
    ({"kind": "matches", "constraint": "^2.0.0-rc.1", "version": "2.1.0-rc.1"}, {"matches": False}),
    ({"kind": "matches", "constraint": "=1.0.0", "version": "1.0.0-rc.1"}, {"matches": False}),
    ({"kind": "matches", "constraint": "=1.0.0-rc.1", "version": "1.0.0-rc.1"}, {"matches": True}),
    (
        {"kind": "matches", "constraint": ">=1.0.0, <2.0.0-rc.2", "version": "2.0.0-rc.1"},
        {"matches": True},
    ),
    (
        {"kind": "matches", "constraint": "^1.0.0 || =2.0.0-rc.1", "version": "2.0.0-rc.1"},
        {"matches": True},
    ),
    (
        {"kind": "matches", "constraint": "^1.0.0 || ^3.0.0", "version": "2.0.0"},
        {"matches": False},
    ),
    # ------------------------------------------------------------------ filter
    (
        {
            "kind": "filter",
            "constraint": "^1.0.0",
            "versions": ["2.0.0", "1.0.0", "1.9.9", "1.0.0-rc.1", "0.9.0"],
        },
        {"versions": ["1.0.0", "1.9.9"]},
    ),
    (
        {
            "kind": "filter",
            "constraint": ">=1.0.0-alpha, <1.0.0",
            "versions": ["1.0.0-alpha", "1.0.0-beta", "1.0.0", "0.9.9"],
        },
        {"versions": ["1.0.0-alpha", "1.0.0-beta"]},
    ),
    # -------------------------------------------------------------------- sort
    (
        {
            "kind": "sort",
            "versions": [
                "1.0.0",
                "1.0.0-rc.1",
                "1.0.0-beta.11",
                "1.0.0-beta.2",
                "1.0.0-alpha.beta",
                "1.0.0-alpha.1",
                "1.0.0-alpha",
                "0.9.9",
            ],
        },
        {
            "versions": [
                "0.9.9",
                "1.0.0-alpha",
                "1.0.0-alpha.1",
                "1.0.0-alpha.beta",
                "1.0.0-beta.2",
                "1.0.0-beta.11",
                "1.0.0-rc.1",
                "1.0.0",
            ]
        },
    ),
]
