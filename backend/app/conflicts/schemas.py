from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

Metric = Literal[
    "orr",
    "median_pfs",
    "pfs_hr",
    "median_dor",
    "os_hr",
    "grade3_hepatotoxicity_rate",
    "ild_rate",
    "qtc_over_500_rate",
    "discontinuation_rate",
    "fatal_ae_rate",
    "shelf_life",
    "batch_size",
    "dose_regimen",
    "half_life",
    "impurity_a_limit",
]


class Fact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    metric: Metric
    value: str
    unit: str | None
    population: str | None
    data_cutoff: str | None
    quote: str


class FactsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facts: list[Fact]


class Judgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conflict: bool
    severity: Literal["critical", "major", "minor"]
    reason: str


METRIC_LABELS = {
    "orr": "Objective response rate",
    "median_pfs": "Median PFS",
    "pfs_hr": "PFS hazard ratio",
    "median_dor": "Median duration of response",
    "os_hr": "OS hazard ratio",
    "grade3_hepatotoxicity_rate": "Grade 3+ hepatotoxicity",
    "ild_rate": "ILD rate",
    "qtc_over_500_rate": "QTcF > 500 ms",
    "discontinuation_rate": "Discontinuation due to AEs",
    "fatal_ae_rate": "Fatal adverse events",
    "shelf_life": "Shelf life",
    "batch_size": "Batch size",
    "dose_regimen": "Dose regimen",
    "half_life": "Half-life",
    "impurity_a_limit": "Impurity A limit",
}
CRITICAL = {"dose_regimen"}
MAJOR = {
    "orr",
    "median_pfs",
    "pfs_hr",
    "median_dor",
    "os_hr",
    "grade3_hepatotoxicity_rate",
    "ild_rate",
    "qtc_over_500_rate",
    "discontinuation_rate",
    "fatal_ae_rate",
    "shelf_life",
}


def default_severity(metric: str) -> str:
    return "critical" if metric in CRITICAL else "major" if metric in MAJOR else "minor"
