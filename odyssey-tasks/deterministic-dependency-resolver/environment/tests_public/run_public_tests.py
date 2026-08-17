#!/usr/bin/env python3
"""The visible half of the contract.

    python3 tests_public/run_public_tests.py            # everything
    python3 tests_public/run_public_tests.py 05 12      # only matching example names

Runs `python3 -m depsolve` against the sixteen worked registries and the
thirty-eight worked queries in /app/examples, plus the input and output contract
of SPEC.md section 8, and reports what passed.

This is a floor, not the grading bar. The graded verifier runs 100 checks on
registries and queries it synthesises when it runs, decided by exhaustive
enumeration for the small ones and by a conforming implementation for the rest,
it replays every refutation against the registry, and it times you on registries
of about a thousand packages. Passing everything here means your contract is
right and your semantics agree on 54 worked cases; it does not mean your
preference order or your proofs generalise.
"""

import json
import os
import subprocess
import sys
import time

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(APP, "examples")
STRUCTURE_CHECKER = os.path.join(APP, "public_tools", "proof_structure_check.py")


class Result:
    def __init__(self):
        self.passed = 0
        self.failed = 0
        self.failures = []

    def record(self, name, problem, note=""):
        if problem is None:
            self.passed += 1
            print("  ok       %s%s" % (name, (" (%s)" % note) if note else ""))
        else:
            self.failed += 1
            self.failures.append((name, problem))
            print("  FAILED   %s: %s" % (name, problem))


def run(command, path, timeout=120):
    started = time.time()
    process = subprocess.run(
        [sys.executable, "-m", "depsolve", command, path],
        cwd=APP,
        capture_output=True,
        timeout=timeout,
    )
    return (
        process.returncode,
        process.stdout.decode("utf-8", "replace"),
        process.stderr.decode("utf-8", "replace"),
        time.time() - started,
    )


def parse_stdout(code, stdout, stderr):
    if not stdout.strip():
        tail = stderr.strip().splitlines()
        raise ValueError(
            "no output on stdout (exit %d%s)"
            % (code, ": " + tail[-1] if tail else "")
        )
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("stdout is not exactly one JSON document: %s" % (exc,))


def compare_solution(expected, payload):
    if payload.get("status") != "ok":
        return "status is %r, expected 'ok'" % (payload.get("status"),)
    got = payload.get("solution")
    if not isinstance(got, dict):
        return "'solution' is missing or not an object"
    if got == expected:
        return None
    missing = sorted(set(expected) - set(got))
    extra = sorted(set(got) - set(expected))
    wrong = sorted(
        "%s=%s want %s" % (name, got[name], expected[name])
        for name in set(expected) & set(got)
        if got[name] != expected[name]
    )
    parts = []
    if missing:
        parts.append("missing %s" % ", ".join(missing))
    if extra:
        parts.append("unexpected %s" % ", ".join(extra))
    if wrong:
        parts.append("; ".join(wrong))
    return "solution differs: " + "; ".join(parts)


def check_instances(result, selectors):
    directory = os.path.join(EXAMPLES, "instances")
    print("worked registries")
    for filename in sorted(os.listdir(directory)):
        name = filename[:-5]
        if selectors and not any(token in name for token in selectors):
            continue
        path = os.path.join(directory, filename)
        with open(os.path.join(EXAMPLES, "expected", filename), encoding="utf-8") as handle:
            expected = json.load(handle)
        try:
            code, stdout, stderr, seconds = run("solve", path)
            if code != 0:
                result.record(name, "exit code %d" % (code,))
                continue
            payload = parse_stdout(code, stdout, stderr)
        except (ValueError, subprocess.TimeoutExpired) as exc:
            result.record(name, str(exc))
            continue
        if expected["status"] == "ok":
            result.record(name, compare_solution(expected["solution"], payload),
                          "%.2fs" % seconds)
            continue
        if payload.get("status") != "unsatisfiable":
            result.record(name, "status is %r, expected 'unsatisfiable'"
                          % (payload.get("status"),))
            continue
        if "proof" not in payload:
            result.record(name, "'proof' is missing")
            continue
        structure = subprocess.run(
            [sys.executable, STRUCTURE_CHECKER, "-"],
            input=json.dumps(payload).encode("utf-8"),
            capture_output=True,
        )
        if structure.returncode != 0:
            result.record(
                name,
                "the refutation failed the structure check: %s"
                % structure.stdout.decode("utf-8", "replace").strip(),
            )
            continue
        result.record(name, None, structure.stdout.decode("utf-8", "replace").strip())


def check_queries(result, selectors):
    if selectors:
        return
    print("worked queries")
    path = os.path.join(EXAMPLES, "queries.json")
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    with open(os.path.join(EXAMPLES, "queries.expected.json"), encoding="utf-8") as handle:
        expected = json.load(handle)["answers"]
    try:
        code, stdout, stderr, _ = run("match", path)
        if code != 0:
            result.record("match", "exit code %d" % (code,))
            return
        payload = parse_stdout(code, stdout, stderr)
    except (ValueError, subprocess.TimeoutExpired) as exc:
        result.record("match", str(exc))
        return
    if payload.get("status") != "ok":
        result.record("match", "status is %r, expected 'ok'" % (payload.get("status"),))
        return
    answers = payload.get("answers")
    if not isinstance(answers, list):
        result.record("match", "'answers' is missing or not an array")
        return
    by_id = {
        answer.get("id"): answer for answer in answers if isinstance(answer, dict)
    }
    keys = {
        "version_valid": "ok",
        "constraint_valid": "ok",
        "compare": "result",
        "matches": "matches",
        "filter": "versions",
        "sort": "versions",
    }
    for index, query in enumerate(document["queries"]):
        key = keys[query["kind"]]
        want = expected[index][key]
        answer = by_id.get(query["id"])
        label = "%s %s" % (query["id"], query["kind"])
        if answer is None:
            result.record(label, "no answer carried id %r" % (query["id"],))
            continue
        got = answer.get(key)
        if isinstance(want, bool) or isinstance(got, bool):
            same = want is got
        else:
            same = type(want) is type(got) and want == got
        result.record(label, None if same else "expected %r, got %r" % (want, got))


def check_contract(result, selectors):
    if selectors:
        return
    print("input and output contract")
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        broken = os.path.join(directory, "broken.json")
        with open(broken, "w", encoding="utf-8") as handle:
            handle.write('{"root": {"dependencies": {')
        bad_version = os.path.join(directory, "bad-version.json")
        with open(bad_version, "w", encoding="utf-8") as handle:
            json.dump(
                {"root": {"dependencies": {}}, "packages": {"amber-core": {"1.2": {}}}},
                handle,
            )
        bad_constraint = os.path.join(directory, "bad-constraint.json")
        with open(bad_constraint, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "root": {"dependencies": {"amber-core": ">=1.2"}},
                    "packages": {"amber-core": {"1.2.0": {}}},
                },
                handle,
            )
        empty = os.path.join(directory, "empty-root.json")
        with open(empty, "w", encoding="utf-8") as handle:
            json.dump(
                {"root": {"dependencies": {}}, "packages": {"amber-core": {"1.0.0": {}}}},
                handle,
            )

        for label, path in (
            ("rejects malformed JSON", broken),
            ("rejects a bad version", bad_version),
            ("rejects a bad constraint", bad_constraint),
        ):
            try:
                code, stdout, stderr, _ = run("solve", path)
            except subprocess.TimeoutExpired as exc:
                result.record(label, str(exc))
                continue
            if code != 2:
                result.record(label, "exit code %d, expected 2" % (code,))
                continue
            try:
                payload = parse_stdout(code, stdout, stderr)
            except ValueError as exc:
                result.record(label, str(exc))
                continue
            result.record(
                label,
                None
                if payload.get("status") == "error"
                else "status is %r, expected 'error'" % (payload.get("status"),),
            )

        try:
            code, stdout, stderr, _ = run("solve", empty)
            payload = parse_stdout(code, stdout, stderr)
            problem = (
                "exit code %d, expected 0" % (code,)
                if code != 0
                else compare_solution({}, payload)
            )
        except (ValueError, subprocess.TimeoutExpired) as exc:
            problem = str(exc)
        result.record("an empty root resolves to an empty solution", problem)

        try:
            code, _, _, _ = run("nonsense", empty)
            problem = None if code == 2 else "exit code %d, expected 2" % (code,)
        except subprocess.TimeoutExpired as exc:
            problem = str(exc)
        result.record("rejects an unknown command", problem)


def main(argv):
    selectors = argv[1:]
    result = Result()
    check_instances(result, selectors)
    check_queries(result, selectors)
    check_contract(result, selectors)
    print("")
    print("%d passed, %d failed" % (result.passed, result.failed))
    if result.failed:
        print("")
        print("first failures:")
        for name, problem in result.failures[:5]:
            print("  %s: %s" % (name, problem))
        return 1
    print("the visible contract holds; the graded corpora are larger and hidden")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
