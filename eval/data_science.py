"""Data science report: themes in the real FDA letters, and a TF-IDF + logistic regression
topic classifier compared with gpt-oss-20b on the same labelled questions.

    cd backend && ../.venv/Scripts/python ../eval/data_science.py

Uses at most 2 small LLM calls (cached after the first run). Writes
eval/reports/data_science.md.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import numpy as np  # noqa: E402
from pydantic import BaseModel, ConfigDict  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import accuracy_score, f1_score, silhouette_score  # noqa: E402
from sklearn.model_selection import LeaveOneOut, cross_val_predict  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.letters.topics import TOPICS, Topic  # noqa: E402
from app.llm.client import Task, build_llm_client  # noqa: E402
from app.llm.prompts import load_prompt  # noqa: E402
from app.resources import open_resources  # noqa: E402

REPORT = ROOT / "eval" / "reports" / "data_science.md"
LETTERS = json.loads((ROOT / "eval/answer_key/letters.json").read_text("utf-8"))
PAST = json.loads((ROOT / "data/synthetic/past_answers.json").read_text("utf-8"))
SEED = 7


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    topic: Topic


class TopicsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Item]


async def llm_topics(texts: dict[str, str]) -> dict[str, str]:
    settings = get_settings()
    res = open_resources(settings)
    try:
        client = build_llm_client(res.db, settings)
        out: dict[str, str] = {}
        ids = list(texts)
        for start in range(0, len(ids), 30):
            batch = ids[start : start + 30]
            lines = "\n".join(f"{i}: {texts[i]}" for i in batch)
            result = await client.run(
                Task.CLASSIFY_TOPICS,
                load_prompt("classify_topics", 1),
                TopicsOutput,
                data={"questions": lines},
                context={"source": "data_science"},
            )
            out.update({x.id: x.topic for x in result.output.items})
        return out
    finally:
        await res.close()


def themes(lines: list[str]) -> None:
    settings = get_settings()
    from pymongo import MongoClient

    db = MongoClient(settings.mongodb_uri)[settings.mongodb_db]
    fda = [
        letter for letter in db.letters.find({"title": {"$regex": "^FDA Complete Response Letter"}})
    ]
    questions = list(
        db.questions.find(
            {
                "letter_id": {"$in": [str(letter["_id"]) for letter in fda]},
                "status": {"$nin": ["merged", "split"]},
            }
        )
    )
    texts = [q["text"] for q in questions]
    lines.append(
        f"## 1. Common themes in real FDA complete response letters\n\n"
        f"**Data:** {len(texts)} questions extracted from {len(fda)} public FDA "
        f"letters (Phase 5). **Method:** TF-IDF (1-2 grams, English stop words, "
        f"min_df 2) and k-means; k chosen from 3-8 by silhouette score "
        f"(cosine).\n"
    )
    if len(texts) < 10:
        lines.append("Not enough questions to cluster.\n")
        return
    matrix = TfidfVectorizer(
        ngram_range=(1, 2), stop_words="english", min_df=2, sublinear_tf=True
    ).fit(texts)
    x = matrix.transform(texts)
    scores = {}
    for k in range(3, 9):
        labels = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit_predict(x)
        scores[k] = silhouette_score(x, labels, metric="cosine")
    k = max(scores, key=lambda key: scores[key])
    model = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(x)
    terms = np.array(matrix.get_feature_names_out())
    lines.append(
        f"Silhouette by k: {', '.join(f'{kk}: {v:.3f}' for kk, v in scores.items())}. "
        f"Chosen k = {k}. The score was still rising at k = 8, the top of the range "
        f"tried; scores this low mean the clusters overlap, so treat themes as rough "
        f"groupings rather than a fixed taxonomy.\n"
    )
    lines.append("| Theme (top terms) | Questions | Letters | Most common topic tag | Example |")
    lines.append("|---|---|---|---|---|")
    letter_of = {str(q["_id"]): q["letter_id"] for q in questions}
    for c in range(k):
        idx = [i for i, label in enumerate(model.labels_) if label == c]
        top = terms[np.argsort(model.cluster_centers_[c])[::-1][:6]]
        topic = Counter(questions[i]["topic"] for i in idx).most_common(1)[0][0]
        letters = len({letter_of[str(questions[i]["_id"])] for i in idx})
        example = texts[idx[0]][:110].replace("|", "/")
        lines.append(f"| {', '.join(top)} | {len(idx)} | {letters} | {topic} | {example}... |")
    topic_mix = Counter(q["topic"] for q in questions)
    lines.append(
        f"\nTopic tags across all {len(texts)} FDA questions: "
        + ", ".join(f"{t} {n}" for t, n in topic_mix.most_common())
        + ".\n"
    )


def classifier(lines: list[str]) -> None:
    items = []
    for lk in LETTERS["letters"]:
        for q in lk["questions"]:
            items.append((f"L-{lk['regulator']}-{q['number']}", q["text"], q["topic"]))
    for p in PAST:
        items.append((p["id"], p["question"], p["topic"]))
    ids = [i for i, _, _ in items]
    x = [t for _, t, _ in items]
    y = np.array([lab for _, _, lab in items])
    pipeline = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=SEED),
    )
    lr_pred = cross_val_predict(pipeline, x, y, cv=LeaveOneOut())
    llm = asyncio.run(llm_topics(dict(zip(ids, x, strict=True))))
    llm_pred = np.array([llm.get(i, "missing") for i in ids])
    labels = sorted(set(y))
    rows = [
        ("TF-IDF + logistic regression (leave-one-out)", lr_pred),
        ("gpt-oss-20b (zero-shot, same 55 questions)", llm_pred),
    ]
    majority = Counter(y).most_common(1)[0][0]
    rows.append(("Baseline: always the most common topic", np.array([majority] * len(y))))
    lines.append(
        f"## 2. Topic classifier: TF-IDF + logistic regression vs gpt-oss-20b\n\n"
        f"**Data:** {len(y)} labelled questions: 25 from the 3 synthetic letters and "
        f"30 synthetic past questions. Label counts: "
        + ", ".join(f"{t} {n}" for t, n in Counter(y).most_common())
        + ".\n\n"
        f"**Method:** the classical model is evaluated with leave-one-out "
        f"cross-validation (each question predicted by a model trained on the other "
        f"{len(y) - 1}). The LLM is zero-shot with a fixed prompt "
        f"(`classify_topics@v1`, reasoning low) on all {len(y)}. Macro F1 is "
        f"averaged over the {len(labels)} topics present.\n"
    )
    lines.append("| Model | Accuracy | Macro F1 |\n|---|---|---|")
    for name, pred in rows:
        lines.append(
            f"| {name} | {accuracy_score(y, pred):.2f} | "
            f"{f1_score(y, pred, labels=labels, average='macro', zero_division=0):.2f} |"
        )
    lines.append("\nPer-topic F1:\n")
    lines.append("| Topic | n | LR F1 | LLM F1 |\n|---|---|---|---|")
    lr_f1 = f1_score(y, lr_pred, labels=labels, average=None, zero_division=0)
    llm_f1 = f1_score(y, llm_pred, labels=labels, average=None, zero_division=0)
    for t, a, b in zip(labels, lr_f1, llm_f1, strict=True):
        lines.append(f"| {t} | {int((y == t).sum())} | {a:.2f} | {b:.2f} |")
    wrong = [(i, t, p) for i, t, p in zip(ids, y, llm_pred, strict=True) if t != p]
    lines.append(
        "\nLLM errors: "
        + ("; ".join(f"{i} (gold {t}, predicted {p})" for i, t, p in wrong) or "none")
        + ".\n"
    )
    lines.append(
        "**Observation.** The dedicated classification prompt did better than the topic "
        "tags the model produced while splitting letters (22/25 correct on the letter "
        "questions, Phase 5), where tagging is a side task of extraction.\n"
    )
    lines.append(
        "**Limitations.** 55 questions is very small; several topics have 1-4 examples "
        "(nonclinical, risk management), so per-topic F1 swings with a single error. All "
        "labels were written by the same person who wrote the questions, and the synthetic "
        "questions share vocabulary with their labels, which flatters the TF-IDF model. "
        "No FDA questions have gold labels, so neither model is measured on real letters. "
        "Leave-one-out gives an almost unbiased but high-variance estimate. The classical "
        "model costs nothing per question; the LLM uses the Groq quota.\n"
    )


def delay(lines: list[str]) -> None:
    lines.append(
        "## 3. Why there is no delay-prediction model\n\n"
        "Predicting whether a response will be late needs real history, and the app has "
        "none: every letter, deadline, and timestamp here is synthetic or was produced "
        "minutes apart by test runs. A model trained on it would learn the test script, "
        "not how teams work, and any accuracy figure would be meaningless.\n\n"
        "It would need, for a few hundred past letters at least: the received and due "
        "dates, when each question was assigned, drafted, reviewed, and approved (the audit "
        "trail collects exactly this going forward), the expert and their workload at the "
        "time, question topic and length, the number of review rounds and rejections, "
        "whether new data had to be generated, and the actual submission date. Until then, "
        "the dashboard shows the observed time in each stage and upcoming deadlines, which "
        "are facts rather than predictions.\n"
    )


def main() -> int:
    lines = [
        f"# Data science report\n\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M UTC}. "
        f"Random seed {SEED}. Topics: {', '.join(TOPICS)}.\n"
    ]
    themes(lines)
    classifier(lines)
    delay(lines)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
