"""The evaluation's metric functions, on saved data (no database, no LLM)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))

from metrics import (  # type: ignore[import-not-found]  # noqa: E402
    macro_f1,
    match_questions,
    precision_recall,
    regressions,
    same_question,
)


def test_question_matching_tolerates_numbering_and_spacing() -> None:
    assert same_question("1. Provide the data.", "Provide  the data")
    assert not same_question("Provide the stability data.", "Describe hepatotoxicity.")
    pairs = match_questions(
        ["A request about X", "Another about Y"],
        ["another about y", "unrelated", "a request about x"],
    )
    assert sorted(pairs) == [(0, 2), (1, 0)]


def test_precision_recall_and_macro_f1() -> None:
    assert precision_recall(8, 10, 16) == pytest.approx(
        {"precision": 0.8, "recall": 0.5, "f1": 2 * 0.8 * 0.5 / 1.3}
    )
    assert macro_f1(["a", "a", "b"], ["a", "a", "b"]) == 1.0
    assert macro_f1(["a", "b"], ["a", "a"]) == pytest.approx((2 / 3 + 0) / 2)


def test_regressions_against_baseline() -> None:
    baseline = {"recall": 0.9, "precision": 0.8}
    assert regressions({"recall": 0.89, "precision": 0.8}, baseline) == []
    problems = regressions({"recall": 0.85}, baseline)
    assert any(p.startswith("recall") for p in problems)
    assert any(p.startswith("precision: missing") for p in problems)


def test_saved_baseline_and_answer_keys_are_consistent() -> None:
    baseline = json.loads((ROOT / "eval" / "baseline.json").read_text("utf-8"))
    assert set(baseline) >= {"splitting_recall", "refusal_share", "contradiction_recall"}
    assert all(0.0 <= v <= 1.0 for v in baseline.values())
    key = json.loads((ROOT / "eval" / "answer_key" / "letters.json").read_text("utf-8"))
    assert key["unanswerable_count"] == 10
    planted = (
        json.loads((ROOT / "eval/answer_key/document_contradictions.json").read_text("utf-8"))[
            "contradictions"
        ]
        + json.loads((ROOT / "eval/answer_key/country_contradictions.json").read_text("utf-8"))[
            "contradictions"
        ]
    )
    assert len(planted) >= 8
