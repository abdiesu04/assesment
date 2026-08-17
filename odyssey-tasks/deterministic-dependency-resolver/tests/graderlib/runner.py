"""Subprocess plumbing for invoking the candidate CLI and the sealed reference."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time

__all__ = ["Outcome", "run_candidate", "run_reference", "parse_document"]

APP_DIR = os.environ.get("ODYSSEY_APP_DIR", "/app")
GRADER_DIR = os.path.dirname(os.path.abspath(__file__))
REFERENCE_DIR = os.path.dirname(GRADER_DIR)


class Outcome:
    __slots__ = ("returncode", "stdout", "stderr", "seconds", "timed_out")

    def __init__(self, returncode, stdout, stderr, seconds, timed_out):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.seconds = seconds
        self.timed_out = timed_out

    @property
    def tail(self):
        text = (self.stderr or "").strip().splitlines()
        return text[-1] if text else ""


def _run(args, cwd, timeout, env_extra=None):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    if env_extra:
        env.update(env_extra)
    start = time.time()
    process = subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except OSError:  # pragma: no cover - the process already exited
            pass
        stdout, stderr = process.communicate()
        timed_out = True
    seconds = time.time() - start
    return Outcome(
        process.returncode,
        (stdout or b"").decode("utf-8", "replace"),
        (stderr or b"").decode("utf-8", "replace"),
        seconds,
        timed_out,
    )


def run_candidate(command, path, timeout):
    """Run the implementation under test exactly as SPEC.md section 8 specifies."""
    return _run(
        [sys.executable, "-m", "depsolve", command, path],
        cwd=APP_DIR,
        timeout=timeout,
    )


def run_reference(command, path, timeout):
    return _run(
        [sys.executable, "-m", "refdepsolve", command, path],
        cwd=GRADER_DIR,
        timeout=timeout,
        env_extra={"PYTHONPATH": GRADER_DIR},
    )


def parse_document(outcome):
    """Parse stdout strictly: exactly one JSON document and nothing else."""
    if outcome.timed_out:
        raise ValueError("the process exceeded its time limit")
    text = outcome.stdout
    if not text.strip():
        raise ValueError(
            "no output on stdout (exit %s%s)"
            % (outcome.returncode, ": " + outcome.tail if outcome.tail else "")
        )
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("stdout is not a single JSON document: %s" % (exc,))
