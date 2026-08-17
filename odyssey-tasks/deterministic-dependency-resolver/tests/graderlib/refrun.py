"""In-process helpers for driving the sealed reference implementation."""

from __future__ import annotations

import sys
import threading

from .refdepsolve.canonical import resolve
from .refdepsolve.queries import answer_all
from .refdepsolve.registry import load_instance

__all__ = ["in_big_stack", "reference_resolve", "reference_answers"]

_STACK_BYTES = 256 * 1024 * 1024


def in_big_stack(function, *args, **kwargs):
    box = {}

    def target():
        try:
            box["value"] = function(*args, **kwargs)
        except BaseException as exc:  # noqa: BLE001 - re-raised on the caller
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


def reference_resolve(document, want_proof=True):
    instance = load_instance(document)
    return instance, in_big_stack(resolve, instance, want_proof)


def reference_answers(document):
    return answer_all(document)
