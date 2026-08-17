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

# Inspection wants the required paths inside a single task directory, the way the
# authoring guide's tree shows them, and rejects an archive that puts them at the
# root ("required file missing", 17 Aug 2026). The nested archive is therefore the
# one to upload; the flat one is kept only as a fallback.
BUNDLE="$OUT_DIR/deterministic-dependency-resolver-nested.zip"
FLAT="$OUT_DIR/deterministic-dependency-resolver-flat.zip"
rm -f "$BUNDLE" "$FLAT" "$OUT_DIR/deterministic-dependency-resolver.zip"
(cd "$TASK_DIR/.." && zip -q -r -X "$BUNDLE" "$(basename "$TASK_DIR")" \
    -x '*__pycache__/*' -x '*.pyc' -x '*.DS_Store' -x '*/odyssey_report.json')
(cd "$TASK_DIR" && zip -q -r -X "$FLAT" . \
    -x '*__pycache__/*' -x '*.pyc' -x '*.DS_Store' -x './odyssey_report.json')

python3 - "$BUNDLE" "$FLAT" <<'PY'
import sys
import zipfile

REQUIRED = (
    "task.toml",
    "instruction.md",
    "environment/Dockerfile",
    "tests/test.sh",
    "solution/solve.sh",
)

for path in sys.argv[1:]:
    with zipfile.ZipFile(path) as archive:
        names = [name.lstrip("./") for name in archive.namelist()]
        total = sum(info.file_size for info in archive.infolist())
        roots = {name.split("/", 1)[0] for name in names if name}
        prefix = "" if "task.toml" in names else sorted(roots)[0] + "/"
        missing = [name for name in REQUIRED if prefix + name not in names]
        junk = [name for name in names if "__pycache__" in name or name.endswith(".pyc")]
    label = "root-level" if not prefix else "nested under %s" % prefix
    print(
        "%s: %s, %d entries, %.1f KiB uncompressed%s%s"
        % (
            path.rsplit("/", 1)[-1],
            label,
            len(names),
            total / 1024,
            "" if not missing else "; MISSING %s" % ", ".join(missing),
            "" if not junk else "; %d stray build artefacts" % len(junk),
        )
    )
    if missing or junk:
        raise SystemExit("bundle %s is not shippable" % path)
PY
echo "upload $BUNDLE"
echo "(fallback, root-level layout: $FLAT)"
