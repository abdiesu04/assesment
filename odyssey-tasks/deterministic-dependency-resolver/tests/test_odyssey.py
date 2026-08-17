"""One pytest case per graded check, so reward tracks the fraction that pass."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import grade

_REPORT = grade.evaluate_once()
_RESULTS = _REPORT["results"]


@pytest.mark.parametrize(
    "case", _RESULTS, ids=[result["id"] for result in _RESULTS]
)
def test_graded_check(case):
    assert case["passed"], case["detail"]
