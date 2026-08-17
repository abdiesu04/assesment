"""Seeded synthesis of registries and semantics queries.

Nothing here is baked into the image: the graded corpora are synthesised at
verification time from a salt the agent never sees, so an expected answer cannot
be memorised. Satisfiable families are built around a planted assignment (which
guarantees a solution exists) while the *canonical* answer is generally not the
planted one - finding it still requires solving the instance.
"""

from __future__ import annotations

import random

__all__ = [
    "make_small",
    "make_medium",
    "make_unsat",
    "make_hard",
    "make_query_document",
]

_PREFIXES = (
    "async", "blaze", "bright", "canvas", "cobalt", "delta", "ember", "fluent",
    "granite", "harbor", "indigo", "jasper", "kestrel", "lumen", "marble",
    "nimbus", "onyx", "pebble", "quartz", "ripple", "sable", "tundra", "umber",
    "verdant", "willow", "xenon", "yarrow", "zephyr",
)
_SUFFIXES = (
    "cache", "codec", "config", "core", "crypto", "fmt", "graph", "http", "io",
    "json", "log", "math", "net", "parse", "pool", "queue", "runtime", "sched",
    "serde", "stream", "sync", "text", "time", "trace", "utf8", "yaml",
)
_TAGS = ("alpha", "beta", "rc", "dev", "pre", "next")


def _names(rng, count):
    pool = ["%s-%s" % (prefix, suffix)
            for prefix in _PREFIXES
            for suffix in _SUFFIXES]
    if count > len(pool):
        pool.extend(
            "%s-%s-%s" % (prefix, suffix, extra)
            for prefix in _PREFIXES
            for suffix in _SUFFIXES
            for extra in _SUFFIXES[:14]
        )
    rng.shuffle(pool)
    if count > len(pool):  # pragma: no cover - guarded by the callers
        raise ValueError("name pool exhausted")
    return pool[:count]


def _version_ladder(rng, count, allow_prerelease):
    """A strictly increasing ladder of version strings for one package."""
    major = rng.choice((0, 0, 1, 1, 1, 2, 3))
    minor = rng.randrange(0, 4)
    patch = rng.randrange(0, 4)
    ladder = []
    for _ in range(count):
        text = "%d.%d.%d" % (major, minor, patch)
        if allow_prerelease and rng.random() < 0.18:
            tag = rng.choice(_TAGS)
            if rng.random() < 0.5:
                ladder.append("%s-%s.%d" % (text, tag, rng.randrange(0, 3)))
            else:
                ladder.append("%s-%s" % (text, tag))
            # A prerelease is followed by its own release, which sorts above it.
            ladder.append(text)
        else:
            ladder.append(text)
        bump = rng.random()
        if bump < 0.5:
            patch += rng.randrange(1, 4)
        elif bump < 0.85:
            minor += rng.randrange(1, 3)
            patch = 0
        else:
            major += 1
            minor = 0
            patch = 0
    return ladder[:count]


def _core(text):
    base = text.split("-", 1)[0]
    return tuple(int(part) for part in base.split("."))


def _add_gate_traps(rng, packages, chance):
    """Append an unfinished version just above each package's newest release.

    No constraint in the registry can name a prerelease of that core, so the gate
    of SPEC.md section 3.3 keeps these versions out of every solution and they
    change no correct answer. An implementation that forgets the gate will happily
    select one, because ranges like ``^1.0.0`` and ``*`` cover it on precedence
    alone. This is what stops "close enough" version matching from scoring.
    """
    for name in sorted(packages):
        if rng.random() >= chance:
            continue
        versions = packages[name]
        top = max(versions, key=lambda text: (_core(text), "-" not in text))
        major, minor, patch = _core(top)
        trap = "%d.%d.%d-rc.%d" % (major, minor, patch + 1, rng.randrange(1, 4))
        if trap not in versions:
            versions[trap] = {}


def _caret_upper(text):
    major, minor, patch = _core(text)
    if major > 0:
        return (major + 1, 0, 0)
    if minor > 0:
        return (0, minor + 1, 0)
    return (0, 0, patch + 1)


def _satisfying_constraint(rng, ladder, target):
    """A constraint that matches ``target`` (and possibly other rungs)."""
    position = ladder.index(target)
    is_prerelease = "-" in target
    options = ["=%s" % target]
    if not is_prerelease:
        options.append("^%s" % target)
        options.append("~%s" % target)
        lower = None
        for candidate in ladder[: position + 1]:
            if "-" in candidate:
                continue
            if _caret_upper(candidate) == _caret_upper(target):
                lower = candidate
                break
        if lower is not None and lower != target:
            options.append("^%s" % lower)
        higher = None
        for candidate in ladder[position + 1 :]:
            if "-" not in candidate:
                higher = candidate
                break
        if higher is not None:
            options.append(">=%s, <%s" % (target, higher))
        else:
            major, minor, patch = _core(target)
            options.append(">=%s, <%d.0.0" % (target, major + 1))
        if all("-" not in rung for rung in ladder):
            options.append("*")
    else:
        major, minor, patch = _core(target)
        options.append(">=%s, <%d.%d.%d" % (target, major, minor, patch + 1))
        options.append("^%s" % target)
    if rng.random() < 0.22:
        other = rng.choice(ladder)
        branch = "=%s" % other
        if rng.random() < 0.5:
            return "%s || %s" % (rng.choice(options), branch)
        return "%s || %s" % (branch, rng.choice(options))
    return rng.choice(options)


def _impossible_constraint(rng, ladder):
    major = max(_core(rung)[0] for rung in ladder) + rng.randrange(3, 9)
    if rng.random() < 0.5:
        return ">=%d.0.0" % (major,)
    return "=%d.%d.%d" % (major, rng.randrange(0, 3), rng.randrange(0, 3))


def _random_constraint(rng, ladder):
    """A constraint that may or may not be satisfiable."""
    roll = rng.random()
    if roll < 0.55:
        return _satisfying_constraint(rng, ladder, rng.choice(ladder))
    if roll < 0.75:
        return _impossible_constraint(rng, ladder)
    rung = rng.choice(ladder)
    if rng.random() < 0.5:
        return ">%s" % rung
    return "<=%s" % rung


def _build(
    rng,
    package_count,
    version_range,
    dep_range,
    root_count,
    allow_prerelease=True,
    noise=0.0,
    unknown_dep_chance=0.0,
    plant=True,
    gate_trap_chance=0.5,
):
    names = _names(rng, package_count)
    ladders = {}
    for name in names:
        count = rng.randrange(version_range[0], version_range[1] + 1)
        ladders[name] = _version_ladder(rng, count, allow_prerelease)
    targets = {name: rng.choice(ladders[name]) for name in names}

    packages = {name: {version: {} for version in ladders[name]} for name in names}
    for name in names:
        for version in ladders[name]:
            dep_count = rng.randrange(dep_range[0], dep_range[1] + 1)
            candidates = [other for other in names if other != name]
            rng.shuffle(candidates)
            for other in candidates[:dep_count]:
                if plant and version == targets[name]:
                    text = _satisfying_constraint(rng, ladders[other], targets[other])
                elif rng.random() < noise:
                    text = _impossible_constraint(rng, ladders[other])
                else:
                    text = _random_constraint(rng, ladders[other])
                packages[name][version][other] = text
            if (not plant or version != targets[name]) and rng.random() < unknown_dep_chance:
                packages[name][version]["missing-%s" % rng.randrange(100)] = "^1.0.0"

    _add_gate_traps(rng, packages, gate_trap_chance)

    root_names = names[:root_count]
    root = {}
    for name in root_names:
        if plant:
            root[name] = _satisfying_constraint(rng, ladders[name], targets[name])
        else:
            root[name] = _satisfying_constraint(rng, ladders[name], rng.choice(ladders[name]))
    return {"root": {"dependencies": root}, "packages": packages}


def make_small(rng):
    """Small enough to enumerate exhaustively; roughly half are unsatisfiable."""
    plant = rng.random() < 0.5
    return _build(
        rng,
        package_count=rng.randrange(4, 8),
        version_range=(1, 4),
        dep_range=(1, 3) if not plant else (0, 2),
        root_count=rng.randrange(1, 3),
        allow_prerelease=True,
        noise=0.25,
        unknown_dep_chance=0.15,
        plant=plant,
    )


def make_medium(rng):
    """Too big to enumerate, small enough that the reference is instant."""
    style = rng.random()
    if style < 0.4:
        return _build_trapped(
            rng,
            package_count=rng.randrange(18, 46),
            version_range=(3, 8),
            root_count=rng.randrange(3, 7),
            fanout=(1, 3),
        )
    plant = style < 0.75
    return _build(
        rng,
        package_count=rng.randrange(12, 30),
        version_range=(2, 7),
        dep_range=(0, 3) if plant else (1, 3),
        root_count=rng.randrange(2, 5),
        allow_prerelease=True,
        noise=0.3,
        unknown_dep_chance=0.08,
        plant=plant,
    )


def make_unsat(rng):
    """A registry whose root demands two incompatible views of a shared package."""
    depth = rng.randrange(2, 5)
    width = rng.randrange(2, 5)
    shared = "shared-core"
    left_chain = ["left-%d" % index for index in range(depth)]
    right_chain = ["right-%d" % index for index in range(depth)]

    ladder = ["1.%d.0" % index for index in range(width * 2)]
    packages = {shared: {version: {} for version in ladder}}
    low = ladder[: width]
    high = ladder[width :]

    def chain(names, allowed):
        for position, name in enumerate(names):
            versions = {}
            for index in range(rng.randrange(2, 4)):
                version = "%d.0.0" % (index + 1)
                if position + 1 < len(names):
                    versions[version] = {names[position + 1]: "*"}
                else:
                    bound = ">=%s, <%s" % (allowed[0], allowed[-1])
                    if rng.random() < 0.5:
                        bound = "%s || =%s" % (bound, allowed[-1])
                    versions[version] = {shared: bound}
            packages[name] = versions

    chain(left_chain, low)
    chain(right_chain, high + ["%d.0.0" % (int(ladder[-1].split(".")[0]) + 1)])

    filler = _names(rng, rng.randrange(1, 5))
    for name in filler:
        packages[name] = {"1.0.0": {}, "1.1.0": {}}

    root = {left_chain[0]: "*", right_chain[0]: "*"}
    for name in filler[:2]:
        root[name] = "^1.0.0"
    return {"root": {"dependencies": root}, "packages": packages}


def _build_trapped(rng, package_count, version_range, root_count, fanout=(1, 4),
                   gate_trap_chance=0.5):
    """A registry built around a planted assignment plus trap versions.

    Every package carries versions above its planted target whose requirements
    push other packages above *their* targets, and the far end of each trap
    chain is impossible. Newest-first search therefore has to refute a wide,
    deep subtree before it can settle on a version, repeatedly, unless it
    records why each attempt failed. Dependencies are drawn with a preferential
    bias so a handful of packages carry most of the reverse dependencies, the
    way a real registry looks.
    """
    names = _names(rng, package_count)
    ladders = {
        name: _version_ladder(rng, rng.randrange(version_range[0], version_range[1] + 1), False)
        for name in names
    }
    targets = {}
    for name in names:
        ladder = ladders[name]
        upper = max(1, len(ladder) - 2)
        targets[name] = ladder[rng.randrange(0, upper)]

    order = list(names)
    rng.shuffle(order)
    position_of = {name: index for index, name in enumerate(order)}
    popular = order[: max(4, package_count // 12)]
    trap = set(rng.sample(order, max(4, package_count // 4)))
    sink = order[-1]

    def partners(name, count):
        chosen = []
        seen = set()
        start = position_of[name]
        for _ in range(count * 3):
            if len(chosen) >= count:
                break
            if rng.random() < 0.35:
                candidate = rng.choice(popular)
            else:
                span = min(len(order) - 1, 40)
                offset = rng.randrange(1, span + 1)
                candidate = order[(start + offset) % len(order)]
            if candidate == name or candidate in seen:
                continue
            seen.add(candidate)
            chosen.append(candidate)
        return chosen

    packages = {name: {version: {} for version in ladders[name]} for name in names}
    for name in names:
        ladder = ladders[name]
        target_index = ladder.index(targets[name])
        for index, version in enumerate(ladder):
            deps = packages[name][version]
            if index <= target_index:
                for other in partners(name, rng.randrange(fanout[0], fanout[1] + 1)):
                    deps[other] = _satisfying_constraint(
                        rng, ladders[other], targets[other]
                    )
            else:
                for other in partners(name, rng.randrange(2, 4)):
                    if other not in trap:
                        deps[other] = _satisfying_constraint(
                            rng, ladders[other], targets[other]
                        )
                        continue
                    above = ladders[other][ladders[other].index(targets[other]) + 1 :]
                    if above:
                        deps[other] = ">=%s" % (above[0],)
                    else:
                        deps[other] = _impossible_constraint(rng, ladders[other])
                if name in trap and rng.random() < 0.5:
                    deps[sink] = _impossible_constraint(rng, ladders[sink])

    sink_ladder = ladders[sink]
    for version in sink_ladder[sink_ladder.index(targets[sink]) + 1 :]:
        packages[sink][version] = {
            other: _impossible_constraint(rng, ladders[other])
            for other in partners(sink, 2)
        }

    _add_gate_traps(rng, packages, gate_trap_chance)

    root = {}
    for name in order[:root_count]:
        root[name] = _satisfying_constraint(rng, ladders[name], targets[name])
    return {"root": {"dependencies": root}, "packages": packages}


def make_large(rng):
    """Registry-scale: thousands of versions, a closure of hundreds of packages."""
    package_count = rng.randrange(700, 1500)
    return _build_trapped(
        rng,
        package_count=package_count,
        version_range=(4, 11),
        root_count=rng.randrange(12, 30),
        fanout=(1, 4),
    )


# --------------------------------------------------------------- query corpus


def _mutate_version(rng, text):
    """Turn a valid version string into an invalid one."""
    choice = rng.randrange(9)
    major, minor, patch = _core(text)
    if choice == 0:
        return "%d.%d" % (major, minor)
    if choice == 1:
        return "%d.%d.%d.%d" % (major, minor, patch, rng.randrange(5))
    if choice == 2:
        return "0%d.%d.%d" % (major + 1, minor, patch)
    if choice == 3:
        return "%d.%d.%d+build.%d" % (major, minor, patch, rng.randrange(9))
    if choice == 4:
        return "v%d.%d.%d" % (major, minor, patch)
    if choice == 5:
        return "%d.%d.%d-" % (major, minor, patch)
    if choice == 6:
        return "%d.%d.%d-alpha..1" % (major, minor, patch)
    if choice == 7:
        return "%d.%d.%d-01" % (major, minor, patch)
    return " %d.%d.%d" % (major, minor, patch)


_BAD_CONSTRAINTS = (
    ">=1.2", "~>1.2.3", "1.2.3 - 2.0.0", ">=1.0.0 <2.0.0", "^", "", "  ",
    "=1.0.0 |", "^1.0.0 | ^2.0.0", ">=1.0.0,", ",<2.0.0", "^1.0.0 ||",
    "|| ^1.0.0", "^1.0.0 || || ^2.0.0", "==1.0.0", "!=1.0.0", ">1.0.0-",
    "^01.0.0", "*.*.*", ">=1.0.0 <", "~1.2.3.4", "1.x", "^1", "latest",
)


def _query_tier_basic(rng, index):
    kind = rng.choice(("version_valid", "compare", "sort", "matches"))
    if kind == "version_valid":
        text = "%d.%d.%d" % (
            rng.randrange(0, 4),
            rng.randrange(0, 9),
            rng.randrange(0, 9),
        )
        if rng.random() < 0.45:
            text = _mutate_version(rng, text)
        return {"id": index, "kind": "version_valid", "input": text}
    if kind == "compare":
        ladder = _version_ladder(rng, 4, rng.random() < 0.4)
        return {
            "id": index,
            "kind": "compare",
            "left": rng.choice(ladder),
            "right": rng.choice(ladder),
        }
    if kind == "sort":
        ladder = _version_ladder(rng, rng.randrange(4, 8), rng.random() < 0.5)
        shuffled = list(ladder)
        rng.shuffle(shuffled)
        return {"id": index, "kind": "sort", "versions": shuffled}
    ladder = _version_ladder(rng, 5, False)
    return {
        "id": index,
        "kind": "matches",
        "constraint": rng.choice((">=%s" % ladder[1], "<%s" % ladder[3],
                                  "=%s" % ladder[2], "*")),
        "version": rng.choice(ladder),
    }


def _query_tier_ranges(rng, index):
    ladder = _version_ladder(rng, rng.randrange(5, 9), False)
    zero = rng.random() < 0.4
    if zero:
        ladder = ["0.%d.%d" % (index2 // 3, index2 % 3) for index2 in range(7)]
    anchor = rng.choice(ladder)
    if rng.random() < 0.25:
        major, minor, patch = _core(anchor)
        ladder = list(ladder) + ["%d.%d.%d-rc.1" % (major, minor, patch + 1)]
    forms = [
        "^%s" % anchor,
        "~%s" % anchor,
        ">=%s, <%s" % (ladder[0], ladder[-1]),
        "^%s || ^%s" % (ladder[0], ladder[-1]),
        "~%s || =%s" % (anchor, ladder[-1]),
        ">%s, <=%s" % (ladder[0], anchor),
    ]
    constraint = rng.choice(forms)
    if rng.random() < 0.5:
        return {
            "id": index,
            "kind": "filter",
            "constraint": constraint,
            "versions": list(ladder),
        }
    return {
        "id": index,
        "kind": "matches",
        "constraint": constraint,
        "version": rng.choice(ladder),
    }


def _query_tier_hard(rng, index):
    roll = rng.random()
    if roll < 0.12:
        return {
            "id": index,
            "kind": "constraint_valid",
            "input": rng.choice(_BAD_CONSTRAINTS)
            if rng.random() < 0.6
            else rng.choice(("^0.0.3", "~1.2.3 || >=2.0.0-rc.1, <3.0.0", "*",
                             ">=1.0.0-alpha, <1.0.0", "=0.0.0-0")),
        }
    core = "%d.%d.%d" % (rng.randrange(0, 3), rng.randrange(0, 4), rng.randrange(0, 4))
    tag = rng.choice(_TAGS)
    candidate = "%s-%s.%d" % (core, tag, rng.randrange(0, 3))
    pool = [core, candidate, "%s-%s" % (core, tag)]
    major, minor, patch = _core(core)
    pool.append("%d.%d.%d" % (major, minor, patch + 1))
    pool.append("%d.%d.%d-%s" % (major, minor, patch + 1, tag))
    constraints = [
        "^%s" % core,
        "^%s" % candidate,
        ">=%s" % core,
        ">=%s, <%d.%d.%d" % (candidate, major, minor, patch + 1),
        "*",
        "=%s" % candidate,
        "~%s" % candidate,
        ">=%s, <%d.0.0" % (core, major + 2),
        "^%s || =%s" % (core, candidate),
    ]
    if roll < 0.72:
        return {
            "id": index,
            "kind": "matches",
            "constraint": rng.choice(constraints),
            "version": rng.choice(pool),
        }
    return {
        "id": index,
        "kind": "filter",
        "constraint": rng.choice(constraints),
        "versions": pool,
    }


_TIERS = (_query_tier_basic, _query_tier_ranges, _query_tier_hard)


def make_query_document(rng, per_tier):
    """A query document ordered by tier, so partial credit tracks difficulty."""
    queries = []
    for tier in _TIERS:
        for _ in range(per_tier):
            queries.append(tier(rng, len(queries)))
    return {"queries": queries}
