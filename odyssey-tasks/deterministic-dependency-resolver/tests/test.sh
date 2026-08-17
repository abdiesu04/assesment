#!/usr/bin/env bash
# Sealed verifier entrypoint.
#
# Emits one pytest case per graded check (100 of them, so the fraction that pass
# is the score) and then re-states the outcome in machine readable form. The exit
# status is 0 only when the binary success condition holds: at least 80 of the
# 100 checks pass.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

export PYTHONDONTWRITEBYTECODE=0
export ODYSSEY_APP_DIR="${ODYSSEY_APP_DIR:-/app}"

# The grader writes its report to the first of these it can. tests/ is often mounted
# read only, so the report is looked for in the same order rather than assumed here.
REPORT_CANDIDATES="$HERE/odyssey_report.json /logs/odyssey_report.json /tmp/odyssey_report.json"
# Never let a report from an earlier run stand in for this one.
for candidate in $REPORT_CANDIDATES; do rm -f "$candidate" 2>/dev/null || true; done

if python3 -c "import pytest" >/dev/null 2>&1; then
    python3 -m pytest -s -q --no-header -p no:cacheprovider test_odyssey.py
    PYTEST_STATUS=$?
else
    echo "pytest is unavailable; running the grader directly" >&2
    python3 grade.py
    PYTEST_STATUS=$?
fi

REPORT=""
for candidate in $REPORT_CANDIDATES; do
    if [ -f "$candidate" ]; then
        REPORT="$candidate"
        break
    fi
done

if [ -z "$REPORT" ]; then
    echo "the grader produced no report, so it did not finish assembling or running" >&2
    echo "the corpus; this is a grader fault rather than a failed attempt" >&2
    exit "${PYTEST_STATUS:-1}"
fi

python3 - "$REPORT" <<'PYTHON'
import json
import sys

with open(sys.argv[1], "r", encoding="utf-8") as handle:
    report = json.load(handle)

print("")
print("odyssey: deterministic dependency resolver")
print("corpus seed: %s" % (report["seed"],))
print("%-16s %9s" % ("channel", "passed"))
for channel in sorted(report["channels"]):
    bucket = report["channels"][channel]
    print("%-16s %4d/%-4d" % (channel, bucket["passed"], bucket["total"]))
print("%-16s %4d/%-4d" % ("TOTAL", report["passed"], report["total"]))
print("ODYSSEY_SCORE=%.4f" % (report["score"],))
print("ODYSSEY_BINARY_SUCCESS=%s" % ("true" if report["binary_success"] else "false"))
sys.exit(0 if report["binary_success"] else 1)
PYTHON
exit $?
