"""Question topics. Shared by the splitting prompt, the API, and the classifier."""

from __future__ import annotations

from typing import Literal

TOPICS = (
    "efficacy",
    "safety",
    "clinical_pharmacology",
    "quality",
    "nonclinical",
    "labeling",
    "risk_management",
    "facilities_gmp",
    "administrative",
)

Topic = Literal[
    "efficacy",
    "safety",
    "clinical_pharmacology",
    "quality",
    "nonclinical",
    "labeling",
    "risk_management",
    "facilities_gmp",
    "administrative",
]

TOPIC_LABELS = {
    "efficacy": "Efficacy",
    "safety": "Safety",
    "clinical_pharmacology": "Clinical pharmacology",
    "quality": "Quality / CMC",
    "nonclinical": "Nonclinical",
    "labeling": "Labeling",
    "risk_management": "Risk management",
    "facilities_gmp": "Facilities / GMP",
    "administrative": "Administrative",
}
