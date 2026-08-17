"""Command line entry point: ``python3 -m depsolve <solve|match> <file>``."""

from __future__ import annotations

import json
import sys
import threading

from .canonical import resolve
from .queries import answer_all
from .registry import InvalidInstance, load_instance

USAGE = "usage: python3 -m depsolve {solve|match} FILE\n"
_STACK_BYTES = 256 * 1024 * 1024


def _load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _emit(payload):
    json.dump(payload, sys.stdout, separators=(",", ":"), sort_keys=True)
    sys.stdout.write("\n")
    sys.stdout.flush()


def _run_solve(path):
    document = _load(path)
    instance = load_instance(document)
    return resolve(instance)


def _in_big_stack(function, *args):
    """Run in a thread with a large stack: the search recurses per decision."""
    box = {}

    def target():
        try:
            box["value"] = function(*args)
        except BaseException as exc:  # noqa: BLE001 - re-raised on the main thread
            box["error"] = exc

    sys.setrecursionlimit(200000)
    try:
        threading.stack_size(_STACK_BYTES)
    except (ValueError, RuntimeError):  # pragma: no cover - platform dependent
        pass
    thread = threading.Thread(target=target)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box["value"]


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(USAGE)
        return 2
    command, path = argv[1], argv[2]
    try:
        if command == "solve":
            _emit(_in_big_stack(_run_solve, path))
            return 0
        if command == "match":
            _emit({"status": "ok", "answers": answer_all(_load(path))})
            return 0
    except (InvalidInstance, ValueError) as exc:
        _emit({"status": "error", "message": str(exc)})
        return 2
    except OSError as exc:
        _emit({"status": "error", "message": str(exc)})
        return 2
    sys.stderr.write(USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
