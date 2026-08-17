#!/usr/bin/env bash
# Assemble and pack the task bundle.
#
#  1. instruction.md and environment/SPEC.md are generated from one source, so the
#     problem statement the agent is given and the copy on disk cannot drift.
#  2. The grader's sealed copy of the reference implementation is refreshed from
#     the authored source under solution/reference/.
#  3. The result is zipped for upload.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK_DIR="$ROOT/deterministic-dependency-resolver"
OUT_DIR="${1:-$ROOT/dist}"

cat "$ROOT/instruction_head.md" "$ROOT/spec_body.md" > "$TASK_DIR/instruction.md"
cat "$ROOT/spec_head.md" "$ROOT/spec_body.md" > "$TASK_DIR/environment/SPEC.md"

SOURCE="$TASK_DIR/solution/reference/depsolve"
SEALED="$TASK_DIR/tests/graderlib/refdepsolve"
rm -rf "$SEALED"
mkdir -p "$SEALED"
cp "$SOURCE"/*.py "$SEALED"/
chmod +x "$TASK_DIR/tests/test.sh" "$TASK_DIR/solution/solve.sh"
find "$TASK_DIR" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$TASK_DIR" -name '*.pyc' -delete 2>/dev/null || true
rm -f "$TASK_DIR/tests/odyssey_report.json"

python3 - "$TASK_DIR" <<'PY'
import os
import sys
import tomllib

task_dir = sys.argv[1]
required = [
    "task.toml",
    "instruction.md",
    "environment/Dockerfile",
    "tests/test.sh",
    "solution/solve.sh",
]
missing = [name for name in required if not os.path.isfile(os.path.join(task_dir, name))]
if missing:
    raise SystemExit("missing required bundle paths: %s" % ", ".join(missing))

with open(os.path.join(task_dir, "task.toml"), "rb") as handle:
    config = tomllib.load(handle)
for section in ("metadata", "agent", "verifier", "environment"):
    if section not in config:
        raise SystemExit("task.toml is missing the [%s] table" % section)
if not config["metadata"].get("name"):
    raise SystemExit("task.toml declares no metadata.name")
if config["agent"].get("network_mode") == "open":
    raise SystemExit("the rollout must not request open egress")
instruction = os.path.join(task_dir, "instruction.md")
size = os.path.getsize(instruction)
if size < 4000:
    raise SystemExit("instruction.md is only %d bytes; that reads as a stub" % size)
print("structure ok: required paths present, task.toml parses, instruction.md is %d bytes" % size)
PY

mkdir -p "$OUT_DIR"

# Packing is delegated to pack.py, which writes the archives with Python's zipfile
# rather than the zip(1) tool: file entries only, no dot files, fixed timestamps,
# explicit permission bits, and a re-read of each archive afterwards. It prints a
# SHA-256 per archive so the file that reaches the quarantine bucket can be checked
# against the file that was built. Both layouts are written because inspection has
# rejected each of them once with "required file missing" while demonstrably
# containing all five required paths.
rm -f "$OUT_DIR"/deterministic-dependency-resolver*.zip
python3 "$ROOT/pack.py"
