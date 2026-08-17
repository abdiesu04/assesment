#!/usr/bin/env python3
"""Synthesise practice registries at any scale.

    python3 public_tools/gen_practice.py --packages 40 --seed 1 > /tmp/practice.json
    python3 public_tools/gen_practice.py --packages 1200 --versions 8 --seed 7 --out /tmp/big.json

Every registry is built around a planted assignment, so it is always satisfiable,
and it carries trap versions above each planted target whose requirements push
other packages above *their* targets, with impossible requirements at the far end.
That is the shape the graded registries have: newest-first search has to refute a
wide subtree before it can settle on a version.

The generator does not tell you the answer. The planted assignment is *a* solution,
almost never the canonical one, and it is not written to the file. Use it to
benchmark - the graded performance channel uses registries of roughly 700 to 1500
packages and allows max(8s, 4x) where x is a conforming implementation's time on
the same machine.

Prerelease versions appear in the ladders but are never planted, so a resolver that
forgets the gate of section 3.3 will offer versions no constraint admits.
"""

import argparse
import json
import random
import sys

PREFIXES = (
    "amber", "basalt", "cedar", "dusk", "elm", "flint", "gale", "hazel", "iron",
    "juniper", "kelp", "larch", "moss", "nettle", "opal", "pine", "quill",
    "reed", "slate", "thistle", "umbra", "vale", "wren", "yew",
)
SUFFIXES = (
    "alloc", "async", "bus", "cache", "cli", "codec", "core", "db", "diff",
    "fmt", "fs", "http", "index", "json", "lex", "lint", "log", "net", "parse",
    "pool", "proto", "rand", "sched", "store", "sync", "tls", "trace", "url",
)


def names(rng, count):
    pool = ["%s-%s" % (prefix, suffix) for prefix in PREFIXES for suffix in SUFFIXES]
    pool.extend(
        "%s-%s-%s" % (prefix, suffix, extra)
        for prefix in PREFIXES
        for suffix in SUFFIXES
        for extra in SUFFIXES[:12]
    )
    rng.shuffle(pool)
    if count > len(pool):
        raise SystemExit("cannot synthesise %d distinct names" % (count,))
    return pool[:count]


def ladder(rng, count):
    """Ascending version strings; some rungs are prereleases, never planted."""
    major, minor, patch = rng.choice((0, 1, 1, 2)), rng.randrange(0, 3), 0
    rungs = []
    plantable = []
    while len(rungs) < count:
        text = "%d.%d.%d" % (major, minor, patch)
        if rng.random() < 0.15 and len(rungs) + 2 <= count:
            rungs.append("%s-rc.%d" % (text, rng.randrange(1, 3)))
        rungs.append(text)
        plantable.append(text)
        if rng.random() < 0.55:
            patch += rng.randrange(1, 3)
        elif rng.random() < 0.8:
            minor += 1
            patch = 0
        else:
            major += 1
            minor = 0
            patch = 0
    return rungs, [rung for rung in plantable if rung in rungs]


def core(text):
    return tuple(int(part) for part in text.split("-", 1)[0].split("."))


def admits(rng, rungs, target):
    """A constraint that certainly matches ``target`` (a release version)."""
    major, minor, patch = core(target)
    options = ["=%s" % target, "^%s" % target, "~%s" % target]
    higher = [rung for rung in rungs[rungs.index(target) + 1 :] if "-" not in rung]
    if higher:
        options.append(">=%s, <%s" % (target, higher[0]))
    options.append(">=%s, <%d.0.0" % (target, major + 1))
    if rng.random() < 0.15:
        options = ["%s || =%s" % (rng.choice(options), rng.choice(rungs))]
    return rng.choice(options)


def impossible(rng, rungs):
    top = max(core(rung)[0] for rung in rungs) + rng.randrange(3, 8)
    return ">=%d.0.0" % (top,)


def build(rng, package_count, version_count, root_count):
    pool = names(rng, package_count)
    ladders = {}
    plantable = {}
    for name in pool:
        rungs, choices = ladder(rng, rng.randrange(max(2, version_count - 3), version_count + 1))
        ladders[name] = rungs
        plantable[name] = choices
    targets = {}
    for name in pool:
        choices = plantable[name] or ladders[name]
        targets[name] = choices[rng.randrange(0, max(1, len(choices) - 1))]

    order = list(pool)
    rng.shuffle(order)
    popular = order[: max(3, package_count // 12)]
    trap = set(rng.sample(order, max(3, package_count // 4)))

    def partners(name, count):
        chosen = []
        for _ in range(count * 3):
            if len(chosen) >= count:
                break
            candidate = (
                rng.choice(popular) if rng.random() < 0.3 else rng.choice(order)
            )
            if candidate != name and candidate not in chosen:
                chosen.append(candidate)
        return chosen

    packages = {}
    for name in pool:
        rungs = ladders[name]
        target_index = rungs.index(targets[name])
        versions = {}
        for index, rung in enumerate(rungs):
            deps = {}
            if index <= target_index:
                for other in partners(name, rng.randrange(1, 4)):
                    deps[other] = admits(rng, ladders[other], targets[other])
            else:
                for other in partners(name, rng.randrange(1, 3)):
                    if other in trap:
                        above = [
                            rung2
                            for rung2 in ladders[other][
                                ladders[other].index(targets[other]) + 1 :
                            ]
                            if "-" not in rung2
                        ]
                        deps[other] = (
                            ">=%s" % above[0] if above else impossible(rng, ladders[other])
                        )
                    else:
                        deps[other] = admits(rng, ladders[other], targets[other])
            versions[rung] = deps
        packages[name] = versions

    root = {
        name: admits(rng, ladders[name], targets[name])
        for name in order[:root_count]
    }
    return {"root": {"dependencies": root}, "packages": packages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", type=int, default=40)
    parser.add_argument("--versions", type=int, default=8)
    parser.add_argument("--roots", type=int, default=0,
                        help="root dependencies; 0 picks a sensible number")
    parser.add_argument("--seed", default="practice")
    parser.add_argument("--out", default="-")
    args = parser.parse_args()

    if args.packages < 2:
        raise SystemExit("--packages must be at least 2")
    roots = args.roots or max(1, min(args.packages, args.packages // 40 + 3))
    rng = random.Random(args.seed)
    document = build(rng, args.packages, max(2, args.versions), roots)
    text = json.dumps(document, indent=1) + "\n"
    if args.out == "-":
        sys.stdout.write(text)
    else:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
        versions = sum(len(entry) for entry in document["packages"].values())
        sys.stderr.write(
            "wrote %s: %d packages, %d versions, %d root dependencies\n"
            % (args.out, len(document["packages"]), versions, roots)
        )


if __name__ == "__main__":
    main()
