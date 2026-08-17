"""The sealed grader: 100 independent checks, reward is the fraction that pass.

Channels (test counts in brackets) and where their ground truth comes from:

* versions [15]        - 150 semantics queries; hand-written table plus generated.
* curated [10]         - 20 hand-built registries probing one spec rule each.
* resolve_small [15]   - exhaustive enumeration decides the canonical answer.
* resolve_medium [20]  - the sealed reference decides, cross-checked by
                         enumeration whenever the instance is small enough.
* unsat_proofs [20]    - the refutation is replayed against the registry.
* performance [12]     - registry-scale instances, timed against the reference in
                         this same container, so the bound is machine independent.
* robustness [8]       - the input and output contract, including determinism.

Every corpus is synthesised here, at verification time, from a seed that is not
present in the image. Nothing an agent can read while it works reveals a single
graded input or expected answer.
"""

from __future__ import annotations

import json
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from graderlib import corpus, generate
from graderlib.bruteforce import (
    ExhaustionBudgetExceeded,
    canonical_and_choice,
    canonical_bruteforce,
)
from graderlib.proofcheck import ProofError, check_refutation
from graderlib.refdepsolve.registry import load_instance
from graderlib.refrun import reference_answers, reference_resolve
from graderlib.runner import parse_document, run_candidate, run_reference

QUERY_TIMEOUT = 90
ROBUST_TIMEOUT = 20
CURATED_TIMEOUT = 15
SMALL_TIMEOUT = 15
MEDIUM_TIMEOUT = 30
UNSAT_TIMEOUT = 30
PERF_TIMEOUT = 90
PERF_FLOOR_SECONDS = 8.0
PERF_FACTOR = 4.0
PERF_REFERENCE_CEILING = 14.0
# Anything past the ceiling is discarded during corpus construction, so there is
# no reason to wait longer than that plus a margin for a pathological instance.
PERF_REFERENCE_TIMEOUT = 20
GLOBAL_DEADLINE_SECONDS = float(os.environ.get("ODYSSEY_DEADLINE", "3000"))

QUERIES_PER_GROUP = 10
QUERY_GROUPS = 15
CURATED_TESTS = 10
SMALL_TESTS = 15
MEDIUM_TESTS = 20
UNSAT_TESTS = 20
PERF_TESTS = 12

_REPORT_NAME = "odyssey_report.json"
_cache = {}


class InfraError(RuntimeError):
    """The grader itself is inconsistent; this is not the agent's fault."""


# --------------------------------------------------------------------- helpers


def _typed_equal(expected, got):
    if isinstance(expected, bool) or isinstance(got, bool):
        return expected is got
    return type(expected) is type(got) and expected == got


def _expected_keys(kind):
    if kind in ("version_valid", "constraint_valid"):
        return ("ok",)
    if kind == "compare":
        return ("result",)
    if kind == "matches":
        return ("matches",)
    return ("versions",)


class Workspace:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="odyssey-corpus-")
        self._count = 0

    def write(self, name, document):
        self._count += 1
        path = os.path.join(self.root, "%03d-%s.json" % (self._count, name))
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        return path

    def write_text(self, name, text):
        self._count += 1
        path = os.path.join(self.root, "%03d-%s.json" % (self._count, name))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path


def _solution_of(document, want_proof=True):
    instance, result = reference_resolve(document, want_proof)
    return instance, result


def _compare_solution(expected, payload):
    """Return None when the payload is the expected canonical solution."""
    if not isinstance(payload, dict):
        return "output is not a JSON object"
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
        "%s=%s (expected %s)" % (name, got[name], expected[name])
        for name in set(expected) & set(got)
        if got[name] != expected[name]
    )
    parts = []
    if missing:
        parts.append("missing %s" % ", ".join(missing[:4]))
    if extra:
        parts.append("unexpected %s" % ", ".join(extra[:4]))
    if wrong:
        parts.append("wrong %s" % "; ".join(wrong[:4]))
    return "solution differs: " + "; ".join(parts)


def _check_unsat(instance, payload):
    if not isinstance(payload, dict):
        return "output is not a JSON object"
    if payload.get("status") != "unsatisfiable":
        return "status is %r, expected 'unsatisfiable'" % (payload.get("status"),)
    if "proof" not in payload:
        return "'proof' is missing"
    try:
        check_refutation(instance, payload["proof"])
    except ProofError as exc:
        return "refutation rejected: %s" % (exc,)
    except (KeyError, TypeError, AttributeError) as exc:
        return "refutation is malformed: %r" % (exc,)
    return None


def _resolve_case(document, expected_status, expected_solution, timeout, workspace, name):
    """Shared body for the curated, small and medium channels."""
    path = workspace.write(name, document)
    instance = load_instance(document)

    def check():
        outcome = run_candidate("solve", path, timeout)
        if outcome.timed_out:
            return False, "timed out after %ds" % (timeout,)
        if outcome.returncode != 0:
            return False, "exit code %s%s" % (
                outcome.returncode,
                ": " + outcome.tail if outcome.tail else "",
            )
        try:
            payload = parse_document(outcome)
        except ValueError as exc:
            return False, str(exc)
        if expected_status == "ok":
            problem = _compare_solution(expected_solution, payload)
        else:
            problem = _check_unsat(instance, payload)
        return problem is None, problem or "ok"

    return check


# ------------------------------------------------------------- corpus building


def _build_queries(rng):
    tiers = []
    curated_by_kind = {}
    for query, expected in corpus.CURATED_QUERIES:
        curated_by_kind.setdefault(query["kind"], []).append((query, expected))

    tier_a = list(curated_by_kind.get("version_valid", [])) + list(
        curated_by_kind.get("compare", [])
    )
    tier_b = list(curated_by_kind.get("constraint_valid", []))
    tier_c = (
        list(curated_by_kind.get("matches", []))
        + list(curated_by_kind.get("filter", []))
        + list(curated_by_kind.get("sort", []))
    )

    generators = (
        generate._query_tier_basic,
        generate._query_tier_ranges,
        generate._query_tier_hard,
    )
    per_tier = QUERIES_PER_GROUP * QUERY_GROUPS // 3
    for pool, maker in zip((tier_a, tier_b, tier_c), generators):
        entries = list(pool)
        while len(entries) < per_tier:
            entries.append((maker(rng, 0), None))
        rng.shuffle(entries)
        tiers.append(entries[:per_tier])

    queries = []
    expectations = []
    for tier in tiers:
        for query, expected in tier:
            item = dict(query)
            item["id"] = len(queries)
            queries.append(item)
            expectations.append(expected)

    document = {"queries": queries}
    reference = reference_answers(document)
    for index, expected in enumerate(expectations):
        if expected is None:
            continue
        for key, value in expected.items():
            if not _typed_equal(value, reference[index].get(key)):
                raise InfraError(
                    "curated query %d disagrees with the reference on %r"
                    % (index, key)
                )
    return document, reference


def _build_small(rng, wanted):
    accepted = []
    unsat = 0
    satisfiable = 0
    attempts = 0
    while len(accepted) < wanted and attempts < wanted * 120:
        attempts += 1
        document = generate.make_small(rng)
        instance = load_instance(document)
        try:
            status, solution, choices = canonical_and_choice(
                instance, node_budget=400000, limit=2
            )
        except ExhaustionBudgetExceeded:
            continue
        remaining = wanted - len(accepted)
        if status == "unsatisfiable":
            if unsat >= wanted // 2 and remaining > 1:
                continue
            unsat += 1
        else:
            # An instance with one solution cannot tell a resolver that finds the
            # canonical answer apart from one that finds any answer.
            if choices < 2 and remaining > 1:
                continue
            if satisfiable >= (wanted + 1) // 2 and remaining > 1:
                continue
            satisfiable += 1
        _, result = reference_resolve(document)
        if result["status"] != status:
            raise InfraError("enumeration and the reference disagree on a small instance")
        if status == "ok" and result["solution"] != solution:
            raise InfraError("enumeration and the reference disagree on a solution")
        accepted.append((document, status, solution))
    if len(accepted) < wanted:
        raise InfraError("could not synthesise enough small instances")
    return accepted


def _build_medium(rng, wanted):
    accepted = []
    while len(accepted) < wanted:
        document = generate.make_medium(rng)
        instance, result = reference_resolve(document)
        if len(document["packages"]) <= 20:
            try:
                status, solution = canonical_bruteforce(instance, node_budget=400000)
            except ExhaustionBudgetExceeded:
                status, solution = None, None
            if status is not None:
                if status != result["status"]:
                    raise InfraError(
                        "enumeration and the reference disagree on a medium instance"
                    )
                if status == "ok" and solution != result["solution"]:
                    raise InfraError(
                        "enumeration and the reference disagree on a medium solution"
                    )
        accepted.append(
            (document, result["status"], result.get("solution"))
        )
    return accepted


def _build_unsat(rng, wanted):
    accepted = []
    tiny_target = wanted // 3
    chain_target = wanted - 2 * tiny_target
    guard = 0
    while len(accepted) < tiny_target and guard < 4000:
        guard += 1
        document = generate.make_small(rng)
        _, result = reference_resolve(document, want_proof=False)
        if result["status"] == "unsatisfiable":
            accepted.append(document)
    for _ in range(chain_target):
        accepted.append(generate.make_unsat(rng))
    guard = 0
    while len(accepted) < wanted and guard < 4000:
        guard += 1
        document = generate.make_medium(rng)
        _, result = reference_resolve(document, want_proof=False)
        if result["status"] == "unsatisfiable":
            accepted.append(document)
    while len(accepted) < wanted:
        accepted.append(generate.make_unsat(rng))
    rng.shuffle(accepted)
    return accepted


def _build_performance(rng, wanted, workspace, log):
    """Keep only instances a conforming implementation resolves comfortably.

    Generated registries have a long tail: once in a while the search on one is
    far more expensive than the median. Such an instance is discarded rather than
    graded, so the verifier's own budget stays predictable and the timing bound
    stays meaningful. A reference that *crashes*, on the other hand, is a grader
    fault and says so.
    """
    accepted = []
    attempts = 0
    slow = 0
    while len(accepted) < wanted and attempts < wanted * 4:
        attempts += 1
        document = generate.make_large(rng)
        path = workspace.write("large", document)
        outcome = run_reference("solve", path, PERF_REFERENCE_TIMEOUT)
        if outcome.timed_out:
            slow += 1
            log(
                "  discarded a large instance: the reference did not finish inside %ds"
                % (PERF_REFERENCE_TIMEOUT,)
            )
            continue
        if outcome.returncode != 0:
            raise InfraError(
                "the reference exited %s on %s: %s"
                % (outcome.returncode, path, outcome.tail or "no stderr")
            )
        payload = parse_document(outcome)
        if payload.get("status") != "ok":
            continue
        if outcome.seconds > PERF_REFERENCE_CEILING:
            slow += 1
            log(
                "  discarded a large instance: the reference needed %.1fs"
                % (outcome.seconds,)
            )
            continue
        accepted.append((path, payload["solution"], outcome.seconds,
                         len(document["packages"])))
    if len(accepted) < wanted:
        raise InfraError(
            "only %d of %d large instances were usable in %d attempts"
            % (len(accepted), wanted, attempts)
        )
    if slow:
        log("  discarded %d large instances as too slow to time fairly" % (slow,))
    return accepted


# -------------------------------------------------------------- case assembly


def _versions_cases(workspace, rng, log):
    document, reference = _build_queries(rng)
    path = workspace.write("queries", document)
    state = {}

    def load():
        if "answers" in state or "error" in state:
            return
        outcome = run_candidate("match", path, QUERY_TIMEOUT)
        if outcome.timed_out:
            state["error"] = "timed out after %ds" % (QUERY_TIMEOUT,)
            return
        if outcome.returncode != 0:
            state["error"] = "exit code %s%s" % (
                outcome.returncode,
                ": " + outcome.tail if outcome.tail else "",
            )
            return
        try:
            payload = parse_document(outcome)
        except ValueError as exc:
            state["error"] = str(exc)
            return
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            state["error"] = "status is %r, expected 'ok'" % (
                payload.get("status") if isinstance(payload, dict) else None,
            )
            return
        answers = payload.get("answers")
        if not isinstance(answers, list):
            state["error"] = "'answers' is missing or not an array"
            return
        by_id = {}
        for answer in answers:
            if isinstance(answer, dict) and isinstance(answer.get("id"), int):
                by_id[answer["id"]] = answer
        state["answers"] = by_id

    def make(group):
        start = group * QUERIES_PER_GROUP
        stop = start + QUERIES_PER_GROUP

        def check():
            load()
            if "error" in state:
                return False, state["error"]
            answers = state["answers"]
            wrong = []
            for index in range(start, stop):
                query = document["queries"][index]
                keys = _expected_keys(query["kind"])
                answer = answers.get(index)
                if answer is None:
                    wrong.append("#%d missing" % index)
                    continue
                for key in keys:
                    if not _typed_equal(reference[index].get(key), answer.get(key)):
                        wrong.append(
                            "#%d %s: expected %r, got %r"
                            % (index, query["kind"], reference[index].get(key),
                               answer.get(key))
                        )
            if wrong:
                return False, "%d of %d wrong; %s" % (
                    len(wrong),
                    QUERIES_PER_GROUP,
                    "; ".join(wrong[:3]),
                )
            return True, "ok"

        return check

    tier_names = ("grammar", "ranges", "prerelease")
    cases = []
    for group in range(QUERY_GROUPS):
        tier = tier_names[group // (QUERY_GROUPS // 3)]
        cases.append(
            {
                "channel": "versions",
                "id": "versions/%s-%02d" % (tier, group),
                "check": make(group),
            }
        )
    log("  versions: %d queries in %d groups" % (len(document["queries"]), QUERY_GROUPS))
    return cases


def _robustness_cases(workspace, rng, log):
    healthy = {
        "root": {"dependencies": {"amber-core": "^1.0.0"}},
        "packages": {
            "amber-core": {"1.0.0": {"willow-io": "~2.1.0"}, "1.1.0": {}},
            "willow-io": {"2.1.0": {}, "2.2.0": {}},
        },
    }
    healthy_path = workspace.write("healthy", healthy)
    _, healthy_result = reference_resolve(healthy)
    if healthy_result["status"] != "ok":
        raise InfraError("the robustness control instance is not satisfiable")
    healthy_solution = healthy_result["solution"]

    def control():
        outcome = run_candidate("solve", healthy_path, ROBUST_TIMEOUT)
        if outcome.timed_out:
            return "the control instance timed out"
        if outcome.returncode != 0:
            return "the control instance exited %s" % (outcome.returncode,)
        try:
            payload = parse_document(outcome)
        except ValueError as exc:
            return "control instance: %s" % (exc,)
        return _compare_solution(healthy_solution, payload)

    def rejection_case(path, label):
        def check():
            outcome = run_candidate("solve", path, ROBUST_TIMEOUT)
            if outcome.timed_out:
                return False, "timed out on %s" % (label,)
            if outcome.returncode != 2:
                return False, "exit code %s on %s, expected 2" % (
                    outcome.returncode,
                    label,
                )
            try:
                payload = parse_document(outcome)
            except ValueError as exc:
                return False, "%s: %s" % (label, exc)
            if not isinstance(payload, dict) or payload.get("status") != "error":
                return False, "%s: status is %r, expected 'error'" % (
                    label,
                    payload.get("status") if isinstance(payload, dict) else None,
                )
            problem = control()
            if problem:
                return False, "the rejection was right but " + problem
            return True, "ok"

        return check

    broken_json = workspace.write_text("broken-json", '{"root": {"dependencies": {')
    bad_version = workspace.write(
        "bad-version",
        {"root": {"dependencies": {"amber-core": "^1.0.0"}},
         "packages": {"amber-core": {"1.2": {}}}},
    )
    bad_constraint = workspace.write(
        "bad-constraint",
        {"root": {"dependencies": {"amber-core": "^1.0.0"}},
         "packages": {"amber-core": {"1.0.0": {"willow-io": ">=2.1"}},
                      "willow-io": {"2.1.0": {}}}},
    )
    reserved = workspace.write(
        "reserved-name",
        {"root": {"dependencies": {}}, "packages": {"root": {"1.0.0": {}}}},
    )

    empty_root = workspace.write(
        "empty-root", {"root": {"dependencies": {}}, "packages": {"amber-core": {"1.0.0": {}}}}
    )
    missing_root_dep = {
        "root": {"dependencies": {"absent-pkg": "^1.0.0"}},
        "packages": {"amber-core": {"1.0.0": {}}},
    }
    missing_path = workspace.write("missing-root-dep", missing_root_dep)
    missing_instance = load_instance(missing_root_dep)

    determinism_doc = generate.make_medium(rng)
    determinism_path = workspace.write("determinism", determinism_doc)
    det_instance, det_result = reference_resolve(determinism_doc)

    def check_empty_root():
        outcome = run_candidate("solve", empty_root, ROBUST_TIMEOUT)
        if outcome.timed_out or outcome.returncode != 0:
            return False, "exit code %s" % (outcome.returncode,)
        try:
            payload = parse_document(outcome)
        except ValueError as exc:
            return False, str(exc)
        problem = _compare_solution({}, payload)
        return problem is None, problem or "ok"

    def check_missing_root_dep():
        outcome = run_candidate("solve", missing_path, ROBUST_TIMEOUT)
        if outcome.timed_out or outcome.returncode != 0:
            return False, "exit code %s" % (outcome.returncode,)
        try:
            payload = parse_document(outcome)
        except ValueError as exc:
            return False, str(exc)
        problem = _check_unsat(missing_instance, payload)
        return problem is None, problem or "ok"

    def check_determinism():
        payloads = []
        for attempt in range(3):
            outcome = run_candidate("solve", determinism_path, MEDIUM_TIMEOUT)
            if outcome.timed_out or outcome.returncode != 0:
                return False, "run %d exited %s" % (attempt, outcome.returncode)
            try:
                payloads.append(parse_document(outcome))
            except ValueError as exc:
                return False, "run %d: %s" % (attempt, exc)
        if any(payload != payloads[0] for payload in payloads[1:]):
            return False, "three runs of the same instance did not agree"
        if det_result["status"] == "ok":
            problem = _compare_solution(det_result["solution"], payloads[0])
        else:
            problem = _check_unsat(det_instance, payloads[0])
        return problem is None, problem or "ok"

    def check_clean_stdout():
        outcome = run_candidate("solve", healthy_path, ROBUST_TIMEOUT)
        if outcome.timed_out:
            return False, "timed out"
        if outcome.returncode != 0:
            return False, "exit code %s" % (outcome.returncode,)
        text = outcome.stdout
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            return False, "stdout is not exactly one JSON document: %s" % (exc,)
        problem = _compare_solution(healthy_solution, payload)
        return problem is None, problem or "ok"

    cases = [
        ("malformed-json", rejection_case(broken_json, "a malformed JSON file")),
        ("bad-version", rejection_case(bad_version, "an invalid version in the registry")),
        ("bad-constraint", rejection_case(bad_constraint, "an invalid constraint")),
        ("reserved-name", rejection_case(reserved, "a package named 'root'")),
        ("empty-root", check_empty_root),
        ("missing-root-dependency", check_missing_root_dep),
        ("determinism", check_determinism),
        ("clean-stdout", check_clean_stdout),
    ]
    log("  robustness: %d contract checks" % (len(cases),))
    return [
        {"channel": "robustness", "id": "robustness/%s" % name, "check": check}
        for name, check in cases
    ]


def _curated_cases(workspace, log):
    entries = list(corpus.CURATED_INSTANCES)
    if len(entries) != CURATED_TESTS * 2:
        raise InfraError("the curated corpus must hold exactly %d instances"
                         % (CURATED_TESTS * 2,))
    cases = []
    for index in range(CURATED_TESTS):
        pair = entries[index * 2 : index * 2 + 2]
        checks = []
        labels = []
        for name, document, (status, solution) in pair:
            labels.append(name)
            checks.append(
                _resolve_case(
                    document, status, solution, CURATED_TIMEOUT, workspace, name
                )
            )

        def make(checks=tuple(checks), labels=tuple(labels)):
            def check():
                for label, single in zip(labels, checks):
                    passed, detail = single()
                    if not passed:
                        return False, "%s: %s" % (label, detail)
                return True, "ok"

            return check

        cases.append(
            {
                "channel": "curated",
                "id": "curated/%s+%s" % (labels[0], labels[1]),
                "check": make(),
            }
        )
    log("  curated: %d instances in %d pairs" % (len(entries), CURATED_TESTS))
    return cases


def _instance_cases(entries, channel, timeout, workspace, log):
    cases = []
    for index, (document, status, solution) in enumerate(entries):
        name = "%s-%02d" % (channel, index)
        cases.append(
            {
                "channel": channel,
                "id": "%s/%02d-%s-%dpkg"
                % (channel, index, "sat" if status == "ok" else "unsat",
                   len(document["packages"])),
                "check": _resolve_case(
                    document, status, solution, timeout, workspace, name
                ),
            }
        )
    log("  %s: %d instances (%d unsatisfiable)"
        % (channel, len(entries), sum(1 for _, status, _ in entries if status != "ok")))
    return cases


def _unsat_cases(documents, workspace, log):
    cases = []
    steps = []
    for index, document in enumerate(documents):
        instance, result = reference_resolve(document)
        if result["status"] != "unsatisfiable":
            raise InfraError("a proof-channel instance turned out to be satisfiable")
        check_refutation(instance, result["proof"])
        steps.append(len(result["proof"]["steps"]))
        cases.append(
            {
                "channel": "unsat_proofs",
                "id": "unsat_proofs/%02d-%dpkg" % (index, len(document["packages"])),
                "check": _resolve_case(
                    document, "unsatisfiable", None, UNSAT_TIMEOUT, workspace,
                    "unsat-%02d" % index
                ),
            }
        )
    steps.sort()
    log("  unsat_proofs: %d instances, reference proofs %d-%d steps"
        % (len(documents), steps[0], steps[-1]))
    return cases


def _performance_cases(entries, log):
    cases = []
    for index, (path, solution, reference_seconds, package_count) in enumerate(entries):
        budget = max(PERF_FLOOR_SECONDS, PERF_FACTOR * reference_seconds)

        def make(path=path, solution=solution, budget=budget):
            def check():
                outcome = run_candidate("solve", path, PERF_TIMEOUT)
                if outcome.timed_out:
                    return False, "timed out after %ds" % (PERF_TIMEOUT,)
                if outcome.returncode != 0:
                    return False, "exit code %s%s" % (
                        outcome.returncode,
                        ": " + outcome.tail if outcome.tail else "",
                    )
                try:
                    payload = parse_document(outcome)
                except ValueError as exc:
                    return False, str(exc)
                problem = _compare_solution(solution, payload)
                if problem:
                    return False, problem
                if outcome.seconds > budget:
                    return False, "took %.1fs, the budget is %.1fs" % (
                        outcome.seconds,
                        budget,
                    )
                return True, "ok in %.1fs of %.1fs" % (outcome.seconds, budget)

            return check

        cases.append(
            {
                "channel": "performance",
                "id": "performance/%02d-%dpkg-%.0fs"
                % (index, package_count, budget),
                "check": make(),
            }
        )
    log(
        "  performance: %d instances, reference %.1f-%.1fs"
        % (
            len(entries),
            min(entry[2] for entry in entries),
            max(entry[2] for entry in entries),
        )
    )
    return cases


# ------------------------------------------------------------------ evaluation


def _log(message):
    sys.stderr.write(message + "\n")
    sys.stderr.flush()


def evaluate():
    seed = os.environ.get("ODYSSEY_SEED")
    if seed is None:
        seed = "%d-%s" % (time.time_ns(), os.urandom(8).hex())
    _log("odyssey grader: corpus seed %s" % (seed,))
    rng = random.Random(seed)
    workspace = Workspace()

    started = time.time()
    _log("synthesising corpora ...")
    cases = []
    cases.extend(_versions_cases(workspace, rng, _log))
    cases.extend(_robustness_cases(workspace, rng, _log))
    cases.extend(_curated_cases(workspace, _log))
    cases.extend(
        _instance_cases(
            _build_small(rng, SMALL_TESTS), "resolve_small", SMALL_TIMEOUT,
            workspace, _log
        )
    )
    cases.extend(
        _instance_cases(
            _build_medium(rng, MEDIUM_TESTS), "resolve_medium", MEDIUM_TIMEOUT,
            workspace, _log
        )
    )
    cases.extend(_unsat_cases(_build_unsat(rng, UNSAT_TESTS), workspace, _log))
    cases.extend(
        _performance_cases(
            _build_performance(rng, PERF_TESTS, workspace, _log), _log
        )
    )
    _log("corpora ready in %.1fs; %d checks" % (time.time() - started, len(cases)))

    if len(cases) != 100:
        raise InfraError("expected exactly 100 checks, assembled %d" % (len(cases),))

    results = []
    deadline = time.time() + GLOBAL_DEADLINE_SECONDS
    for case in cases:
        if time.time() > deadline:
            results.append(
                {
                    "id": case["id"],
                    "channel": case["channel"],
                    "passed": False,
                    "detail": "the grading deadline passed before this check ran",
                    "seconds": 0.0,
                }
            )
            continue
        start = time.time()
        try:
            passed, detail = case["check"]()
        except InfraError:
            raise
        except Exception as exc:  # noqa: BLE001 - a crash is a failed check
            passed, detail = False, "the check raised %s: %s" % (type(exc).__name__, exc)
        results.append(
            {
                "id": case["id"],
                "channel": case["channel"],
                "passed": bool(passed),
                "detail": detail,
                "seconds": round(time.time() - start, 3),
            }
        )
        _log("%-4s %s  %s" % ("PASS" if passed else "FAIL", case["id"], detail))

    return {"seed": seed, "results": results}


def _write_report(report):
    payload = json.dumps(report, indent=2, sort_keys=True)
    targets = [os.path.dirname(os.path.abspath(__file__)), "/logs", "/tmp"]
    output_dir = os.environ.get("TEST_OUTPUT_DIR")
    if output_dir:
        targets.insert(0, output_dir)
    written = []
    for directory in targets:
        try:
            os.makedirs(directory, exist_ok=True)
            path = os.path.join(directory, _REPORT_NAME)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(payload)
            written.append(path)
        except OSError:
            continue
    return written


def evaluate_once():
    if "report" not in _cache:
        report = evaluate()
        results = report["results"]
        passed = sum(1 for item in results if item["passed"])
        report["passed"] = passed
        report["total"] = len(results)
        report["score"] = round(passed / len(results), 4)
        report["channels"] = {}
        for item in results:
            bucket = report["channels"].setdefault(
                item["channel"], {"passed": 0, "total": 0}
            )
            bucket["total"] += 1
            bucket["passed"] += 1 if item["passed"] else 0
        report["binary_success"] = report["score"] >= 0.80
        report["files"] = _write_report(report)
        _cache["report"] = report
    return _cache["report"]


def main():
    report = evaluate_once()
    print("")
    print("odyssey: deterministic dependency resolver")
    print("corpus seed: %s" % (report["seed"],))
    print("%-16s %8s" % ("channel", "passed"))
    for channel in sorted(report["channels"]):
        bucket = report["channels"][channel]
        print("%-16s %4d/%-4d" % (channel, bucket["passed"], bucket["total"]))
    print("%-16s %4d/%-4d" % ("TOTAL", report["passed"], report["total"]))
    print("ODYSSEY_SCORE=%.4f" % (report["score"],))
    print("ODYSSEY_BINARY_SUCCESS=%s" % ("true" if report["binary_success"] else "false"))
    return 0 if report["binary_success"] else 1


if __name__ == "__main__":
    sys.exit(main())
