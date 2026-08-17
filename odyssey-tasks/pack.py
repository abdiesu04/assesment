#!/usr/bin/env python3
"""Pack the bundle as conservatively as a ZIP can be written.

Inspection rejected both an archive with the required paths at the root and one
that wrapped them in a task directory, both of which demonstrably contained all
five required files. So this builder removes every remaining way an archive can be
unusual, rather than guessing at the layout again:

* file entries only - no directory entries at all;
* no dot files, so nothing an extractor might hide or a scanner might flag;
* names stored with forward slashes, no leading "./", ASCII only, no duplicates;
* fixed timestamps and explicit permission bits, so the output is reproducible;
* plain deflate, no ZIP64, no archive comment, no extra fields.

It writes both layouts and prints the SHA-256 and size of each, so the file that
reaches the quarantine bucket can be checked against the file that was built.
"""

from __future__ import annotations

import hashlib
import os
import stat
import sys
import zipfile

TASK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "deterministic-dependency-resolver")
TASK_NAME = "deterministic-dependency-resolver"
FIXED_DATE = (2026, 1, 1, 0, 0, 0)
EXECUTABLE = {"tests/test.sh", "solution/solve.sh"}
REQUIRED = (
    "task.toml",
    "instruction.md",
    "environment/Dockerfile",
    "tests/test.sh",
    "solution/solve.sh",
)


def collect():
    members = []
    for root, directories, filenames in os.walk(TASK_DIR):
        directories[:] = sorted(d for d in directories if d != "__pycache__"
                                and not d.startswith("."))
        for filename in sorted(filenames):
            if filename.startswith(".") or filename.endswith((".pyc", ".pyo")):
                continue
            if filename == "odyssey_report.json":
                continue
            absolute = os.path.join(root, filename)
            relative = os.path.relpath(absolute, TASK_DIR).replace(os.sep, "/")
            members.append((relative, absolute))
    members.sort()
    names = [name for name, _ in members]
    if len(set(names)) != len(names):
        raise SystemExit("duplicate paths in the bundle")
    missing = [name for name in REQUIRED if name not in names]
    if missing:
        raise SystemExit("bundle is missing %s" % ", ".join(missing))
    for name in names:
        if not name.isascii() or name.startswith("/") or ".." in name.split("/"):
            raise SystemExit("unsafe or non-ascii path: %r" % name)
    return members


def write(path, members, prefix):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, allowZip64=False) as archive:
        for relative, absolute in members:
            info = zipfile.ZipInfo(prefix + relative, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = 0o755 if relative in EXECUTABLE else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.create_system = 3  # unix
            with open(absolute, "rb") as handle:
                archive.writestr(info, handle.read())
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest(), os.path.getsize(path)


def verify(path, prefix):
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad is not None:
            raise SystemExit("corrupt entry in %s: %s" % (path, bad))
        names = archive.namelist()
        for name in REQUIRED:
            if prefix + name not in names:
                raise SystemExit("%s does not contain %s" % (path, prefix + name))
            if not archive.read(prefix + name):
                raise SystemExit("%s is empty in %s" % (name, path))
        directories = [name for name in names if name.endswith("/")]
        if directories:
            raise SystemExit("%s contains directory entries" % (path,))
    return len(names)


def main():
    out_dir = os.path.join(os.path.dirname(TASK_DIR), "dist")
    os.makedirs(out_dir, exist_ok=True)
    members = collect()

    for label, filename, prefix in (
        ("nested under %s/" % TASK_NAME,
         "deterministic-dependency-resolver-nested.zip", TASK_NAME + "/"),
        ("required paths at the archive root",
         "deterministic-dependency-resolver-flat.zip", ""),
    ):
        path = os.path.join(out_dir, filename)
        digest, size = write(path, members, prefix)
        count = verify(path, prefix)
        print("%s" % filename)
        print("  layout   %s" % label)
        print("  entries  %d files, no directory entries" % count)
        print("  size     %d bytes" % size)
        print("  sha256   %s" % digest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
