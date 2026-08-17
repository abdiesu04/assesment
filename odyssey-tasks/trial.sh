#!/usr/bin/env bash
# Run the trial the way the harness would, from the packed archive:
#
#   1. unpack the bundle into a scratch directory;
#   2. build environment/Dockerfile into an image;
#   3. nop run   - tests/ only, expect the floor;
#   4. oracle run - solution/ then tests/, expect full reward.
#
# Both runs use the resources task.toml declares, mount tests/ and solution/ read
# only the way a sealed verifier would, and run with networking disabled.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE="${1:-$ROOT/dist/deterministic-dependency-resolver-nested.zip}"
WORK="${WORK:-/tmp/odyssey-trial}"
IMAGE="odyssey-depsolve:trial"
ENGINE=(sudo podman --storage-driver vfs)
LIMITS=(--cpus 4 --memory 8g --network none)

rm -rf "$WORK"
mkdir -p "$WORK"
(cd "$WORK" && unzip -q "$BUNDLE")
TASK="$(find "$WORK" -maxdepth 2 -name task.toml -printf '%h\n' | head -1)"
if [ -z "$TASK" ]; then
    echo "no task.toml in $BUNDLE" >&2
    exit 1
fi
echo "bundle unpacked at $TASK"

echo ""
echo "=== build"
"${ENGINE[@]}" build --network host -t "$IMAGE" "$TASK/environment" \
    2>&1 | grep -vE "can't raise ambient|^time=" | tail -6 || exit 1

echo ""
echo "=== python version in the image"
"${ENGINE[@]}" run --rm "${LIMITS[@]}" "$IMAGE" python3 -VV 2>&1 | tail -2

echo ""
echo "=== nop run (untouched starting state)"
"${ENGINE[@]}" run --rm "${LIMITS[@]}" \
    -v "$TASK/tests:/tests:ro" \
    "$IMAGE" bash /tests/test.sh > "$WORK/nop.log" 2>&1
NOP_STATUS=$?
grep -E '^(channel|curated|performance|resolve_|robustness|unsat_|versions|TOTAL|ODYSSEY_)' \
    "$WORK/nop.log" || tail -5 "$WORK/nop.log"
echo "exit status: $NOP_STATUS"

echo ""
echo "=== oracle run (reference solution)"
"${ENGINE[@]}" run --rm "${LIMITS[@]}" \
    -v "$TASK/tests:/tests:ro" \
    -v "$TASK/solution:/solution:ro" \
    "$IMAGE" bash -c 'bash /solution/solve.sh && bash /tests/test.sh' \
    > "$WORK/oracle.log" 2>&1
ORACLE_STATUS=$?
grep -E '^(channel|curated|performance|resolve_|robustness|unsat_|versions|TOTAL|ODYSSEY_)' \
    "$WORK/oracle.log" || tail -5 "$WORK/oracle.log"
echo "exit status: $ORACLE_STATUS"

echo ""
echo "=== verdict"
NOP_SCORE="$(grep -o 'ODYSSEY_SCORE=[0-9.]*' "$WORK/nop.log" | tail -1)"
ORACLE_SCORE="$(grep -o 'ODYSSEY_SCORE=[0-9.]*' "$WORK/oracle.log" | tail -1)"
echo "nop    $NOP_SCORE (exit $NOP_STATUS, want a non-zero exit and 0.0000)"
echo "oracle $ORACLE_SCORE (exit $ORACLE_STATUS, want exit 0 and 1.0000)"
if [ "$NOP_SCORE" = "ODYSSEY_SCORE=0.0000" ] && [ "$ORACLE_SCORE" = "ODYSSEY_SCORE=1.0000" ] \
   && [ "$ORACLE_STATUS" -eq 0 ] && [ "$NOP_STATUS" -ne 0 ]; then
    echo "PASS: the bundle behaves as the funnel's oracle and nop stage requires"
    exit 0
fi
echo "FAIL: logs in $WORK/nop.log and $WORK/oracle.log"
exit 1
