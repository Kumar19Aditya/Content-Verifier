"""Pure metric functions used by the evaluation (no database, no LLM): easy to test with
saved data."""

from __future__ import annotations

import re
import statistics
from collections.abc import Iterable, Sequence
from typing import Any


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9.%]+", text.lower()))


def same_question(a: str, b: str) -> bool:
    na, nb = _norm(a), _norm(b)
    if na == nb or na in nb or nb in na:
        return True
    ta, tb = set(na.split()), set(nb.split())
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.8


def match_questions(key: Sequence[str], found: Sequence[str]) -> list[tuple[int, int]]:
    """Greedy one-to-one matching of key questions to found questions."""
    used: set[int] = set()
    pairs = []
    for i, k in enumerate(key):
        j = next((j for j, f in enumerate(found) if j not in used and same_question(k, f)), None)
        if j is not None:
            used.add(j)
            pairs.append((i, j))
    return pairs


def precision_recall(true_positive: int, predicted: int, actual: int) -> dict[str, float]:
    precision = true_positive / predicted if predicted else 0.0
    recall = true_positive / actual if actual else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def macro_f1(gold: Sequence[str], predicted: Sequence[str]) -> float:
    labels = sorted(set(gold))
    scores = []
    for label in labels:
        tp = sum(g == label and p == label for g, p in zip(gold, predicted, strict=True))
        fp = sum(g != label and p == label for g, p in zip(gold, predicted, strict=True))
        fn = sum(g == label and p != label for g, p in zip(gold, predicted, strict=True))
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * p * r / (p + r) if p + r else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


def share(items: Iterable[bool]) -> float:
    values = list(items)
    return sum(values) / len(values) if values else 0.0


def median(values: Iterable[float]) -> float:
    data = list(values)
    return float(statistics.median(data)) if data else 0.0


def regressions(
    current: dict[str, Any], baseline: dict[str, Any], tolerance: float = 0.02
) -> list[str]:
    """Quality metrics (higher is better) that fell more than `tolerance` below baseline."""
    problems = []
    for name, base in baseline.items():
        value = current.get(name)
        if value is None:
            problems.append(f"{name}: missing (baseline {base:.3f})")
        elif value < base - tolerance:
            problems.append(f"{name}: {value:.3f} < baseline {base:.3f} - {tolerance}")
    return problems
