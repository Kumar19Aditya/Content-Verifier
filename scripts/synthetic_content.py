"""Synthetic letters, past answers, and labelled questions for the fictional Examplinib.

Everything here is invented for software testing. Answer keys built from this module are
written to eval/ only; the app's own data (letters as PDFs, past answers without labels) is
written to data/synthetic/.
"""

from __future__ import annotations

TOPICS = [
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

# ---- New letters ------------------------------------------------------------------------
# Each question: (text, topic, answerable, deadline or None). Text is written into the PDF
# exactly; the splitting step must find it verbatim.

LETTERS = [
    {
        "file": "Letter_FDA_Information_Request_2026-11.pdf",
        "regulator": "FDA",
        "country": "US",
        "received_date": "2026-11-02",
        "deadline": "2026-12-15",
        "title": "FDA Information Request - NDA 999001 Examplinib",
        "header": [
            "DEPARTMENT OF HEALTH AND HUMAN SERVICES (fictional reproduction)",
            "Food and Drug Administration - Office of Oncologic Diseases",
            "NDA 999001 - INFORMATION REQUEST",
            "Examplar Therapeutics (fictional) - Attention: Regulatory Affairs",
            "Date: November 2, 2026",
        ],
        "intro": (
            "Please refer to your new drug application for examplinib tablets, 50 mg and "
            "100 mg. We are reviewing your submission and request the following information. "
            "Please respond by December 15, 2026, unless a different date is stated."
        ),
        "sections": [
            (
                "Clinical",
                [
                    (
                        "Provide the confirmed objective response rate by blinded independent central "
                        "review for the ITT population of Study EXM-301, with its 95% confidence "
                        "interval and the data cutoff date.",
                        "efficacy",
                        True,
                        None,
                    ),
                    (
                        "Clarify the incidence of Grade 3 or higher hepatotoxicity in the EXM-301 "
                        "safety population and describe the recommended liver test monitoring.",
                        "safety",
                        True,
                        None,
                    ),
                    (
                        "Submit the final report of the thorough QT study, including the "
                        "concentration-QTc analysis, within 30 days of this letter.",
                        "clinical_pharmacology",
                        False,
                        "2026-12-02",
                    ),
                    (
                        "Provide the human abuse potential assessment for examplinib.",
                        "nonclinical",
                        False,
                        None,
                    ),
                    (
                        "Describe the effect of strong CYP3A4 inhibitors and inducers on examplinib "
                        "exposure and the proposed dose modifications.",
                        "clinical_pharmacology",
                        True,
                        None,
                    ),
                ],
            ),
            (
                "Product Quality",
                [
                    (
                        "Provide the long-term stability data supporting the proposed tablet shelf "
                        "life, including the storage condition.",
                        "quality",
                        True,
                        None,
                    ),
                    (
                        "Provide the elemental impurities risk assessment according to ICH Q3D for "
                        "the drug product.",
                        "quality",
                        False,
                        None,
                    ),
                    (
                        "Provide the extractables and leachables study for the bottle and closure "
                        "system.",
                        "quality",
                        False,
                        None,
                    ),
                ],
            ),
            (
                "Labeling",
                [
                    (
                        "Confirm the recommended dosage and the dose reduction levels for adverse "
                        "reactions proposed in section 2 of the prescribing information.",
                        "labeling",
                        True,
                        None,
                    ),
                ],
            ),
        ],
    },
    {
        "file": "Letter_EMA_Day120_List_of_Questions_2026-10.pdf",
        "regulator": "EMA",
        "country": "EU",
        "received_date": "2026-10-20",
        "deadline": "2027-01-19",
        "title": "EMA Day 120 List of Questions - Examplinib",
        "header": [
            "European Medicines Agency (fictional reproduction)",
            "Committee for Medicinal Products for Human Use (CHMP)",
            "Day 120 List of Questions - Examplinib - EMEA/H/C/009999",
            "Applicant: Examplar Therapeutics (fictional)",
            "Date: 20 October 2026",
        ],
        "intro": (
            "The CHMP has adopted the following list of questions. The clock stop is set and "
            "responses are expected by 19 January 2027."
        ),
        "sections": [
            (
                "Major Objections - Clinical Aspects",
                [
                    (
                        "The applicant should justify the clinical relevance of the progression-free "
                        "survival benefit given that overall survival data are immature, and present "
                        "the current overall survival hazard ratio.",
                        "efficacy",
                        True,
                        None,
                    ),
                    (
                        "The applicant should provide results of the carcinogenicity studies or a "
                        "justification for their absence.",
                        "nonclinical",
                        False,
                        None,
                    ),
                ],
            ),
            (
                "Other Concerns - Clinical Aspects",
                [
                    (
                        "Please discuss the risk of interstitial lung disease, including its "
                        "incidence, fatal cases and the proposed management.",
                        "safety",
                        True,
                        None,
                    ),
                    (
                        "Please provide data on the use of examplinib in patients with moderate or "
                        "severe hepatic impairment.",
                        "clinical_pharmacology",
                        False,
                        None,
                    ),
                    (
                        "Please present the results of the drug interaction study with warfarin.",
                        "clinical_pharmacology",
                        False,
                        None,
                    ),
                    (
                        "Please describe the additional pharmacovigilance activities planned in the "
                        "Risk Management Plan, including the post-authorisation safety study.",
                        "risk_management",
                        True,
                        None,
                    ),
                ],
            ),
            (
                "Other Concerns - Quality Aspects",
                [
                    (
                        "Please state the commercial batch size of the drug substance and provide "
                        "the process performance qualification results.",
                        "quality",
                        True,
                        None,
                    ),
                    (
                        "Please provide the photostability study of the drug product according to "
                        "ICH Q1B.",
                        "quality",
                        False,
                        None,
                    ),
                    (
                        "Please justify the specification limit for impurity EXM-IMP-A.",
                        "quality",
                        True,
                        None,
                    ),
                ],
            ),
        ],
    },
    {
        "file": "Letter_PMDA_Inquiry_2026-11.pdf",
        "regulator": "PMDA",
        "country": "JP",
        "received_date": "2026-11-10",
        "deadline": "2026-12-10",
        "title": "PMDA Inquiry - Examplinib",
        "header": [
            "Pharmaceuticals and Medical Devices Agency (fictional reproduction)",
            "Office of New Drug V - Inquiry No. 3",
            "Product: Examplinib tablets",
            "Applicant: Examplar Therapeutics (fictional)",
            "Date: 10 November 2026",
        ],
        "intro": (
            "Please answer the following inquiries by 10 December 2026. Answers should be "
            "consistent with responses provided to other regulatory authorities."
        ),
        "sections": [
            (
                "Inquiries",
                [
                    (
                        "Explain the efficacy of examplinib in Asian patients in Study EXM-301, "
                        "including the progression-free survival hazard ratio for this subgroup.",
                        "efficacy",
                        True,
                        None,
                    ),
                    (
                        "Present the pharmacokinetics of examplinib in Japanese healthy volunteers.",
                        "clinical_pharmacology",
                        False,
                        None,
                    ),
                    (
                        "Explain whether food affects the exposure of examplinib and how it should be "
                        "taken.",
                        "clinical_pharmacology",
                        True,
                        None,
                    ),
                    (
                        "Provide the incidence of adverse events leading to permanent discontinuation "
                        "and the most common reasons.",
                        "safety",
                        True,
                        None,
                    ),
                    (
                        "Describe the plan for a post-marketing all-case surveillance in Japan.",
                        "risk_management",
                        False,
                        None,
                    ),
                    ("Explain the median duration of response in EXM-301.", "efficacy", True, None),
                    (
                        "Provide the polymorphic form of the drug substance and how it is "
                        "controlled.",
                        "quality",
                        True,
                        None,
                    ),
                ],
            ),
        ],
    },
]

# ---- Past questions with approved answers -------------------------------------------------
# Fields: regulator, country, date, topic, question, answer. Some answers carry planted
# contradictions; they are listed in COUNTRY_CONTRADICTIONS (answer key only).

PAST = [
    (
        "FDA",
        "US",
        "2025-08-14",
        "efficacy",
        "Provide the confirmed objective response rate in EXM-301.",
        "As of the data cutoff of 31 March 2025, the confirmed objective response rate by blinded "
        "independent central review in the ITT population of EXM-301 was 42.0% (89 of 212 "
        "patients; 95% CI 35.3 to 49.0) with examplinib versus 13.7% with docetaxel.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "efficacy",
        "Present the objective response rate and its confidence interval for EXM-301.",
        "At the primary analysis data cutoff of 31 March 2025, the confirmed objective response "
        "rate by BICR in the ITT population was 44.0% with examplinib compared with 13.7% with "
        "docetaxel.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "efficacy",
        "Provide the median progression-free survival and hazard ratio.",
        "Median PFS by BICR was 9.2 months (95% CI 7.9 to 10.6) with examplinib and 4.1 months "
        "with docetaxel; the hazard ratio was 0.48 (95% CI 0.38 to 0.61).",
    ),
    (
        "PMDA",
        "JP",
        "2025-10-21",
        "efficacy",
        "Explain the progression-free survival result of the pivotal study.",
        "In EXM-301, median progression-free survival was 9.6 months with examplinib versus 4.1 "
        "months with docetaxel (HR 0.48), as of the 31 March 2025 data cutoff.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "safety",
        "Describe the incidence of severe hepatotoxicity.",
        "Grade 3 or higher hepatotoxicity occurred in 6.1% of patients (13 of 212) in the EXM-301 "
        "safety population as of 31 March 2025. Two patients met Hy's law laboratory criteria "
        "and recovered after discontinuation.",
    ),
    (
        "Health Canada",
        "CA",
        "2025-11-05",
        "safety",
        "Summarise the hepatic safety of examplinib.",
        "In the EXM-301 safety population (n=212, data cutoff 31 March 2025), Grade 3 or higher "
        "hepatotoxicity was reported in 4.8% of patients. Liver tests are monitored every 2 "
        "weeks for the first 3 months.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "quality",
        "State the proposed shelf life of the tablets.",
        "Based on long-term data at 25 degrees C / 60% RH on three primary batches, a shelf life "
        "of 24 months is proposed for the 50 mg and 100 mg tablets when stored below 25 degrees "
        "C.",
    ),
    (
        "TGA",
        "AU",
        "2026-01-12",
        "quality",
        "Confirm the shelf life and storage conditions.",
        "The tablets have a shelf life of 36 months when stored below 25 degrees C in the "
        "original bottle.",
    ),
    (
        "MHRA",
        "UK",
        "2026-02-03",
        "efficacy",
        "Provide updated response data from the latest data cutoff.",
        "At the updated data cutoff of 30 September 2025, the confirmed objective response rate "
        "by BICR in the ITT population was 43.1% with examplinib.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "clinical_pharmacology",
        "Describe the effect of food on examplinib exposure.",
        "A high-fat meal increased examplinib AUC by 18% and Cmax by 12%, which is not clinically "
        "meaningful. Examplinib may be taken with or without food.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "clinical_pharmacology",
        "Describe the drug-drug interaction potential with CYP3A4 modulators.",
        "Examplinib is primarily metabolised by CYP3A4. Itraconazole increased examplinib AUC "
        "2.9-fold and rifampin decreased AUC by 74%. Strong inducers should be avoided; with "
        "strong inhibitors the dose is reduced to 50 mg once daily.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "clinical_pharmacology",
        "What is the half-life of examplinib?",
        "The mean terminal half-life of examplinib is 31 hours, supporting once-daily dosing. "
        "Steady state is reached by day 8.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "safety",
        "Discuss interstitial lung disease.",
        "Interstitial lung disease or pneumonitis occurred in 1.4% of patients (3 of 212), "
        "including one fatal case. Examplinib is permanently discontinued for ILD of any grade.",
    ),
    (
        "Health Canada",
        "CA",
        "2025-11-05",
        "safety",
        "Describe QTc prolongation findings.",
        "QTcF above 500 ms occurred in 2.8% of patients and an increase of more than 60 ms from "
        "baseline in 4.7%. No torsades de pointes were reported.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "safety",
        "How many patients discontinued because of adverse events?",
        "Adverse events led to permanent discontinuation in 8.5% of patients; the most common "
        "were ALT increased (2.4%) and pneumonitis (1.4%).",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "labeling",
        "Confirm the recommended dose.",
        "The recommended dose of examplinib is 150 mg orally once daily, with or without food, "
        "until disease progression or unacceptable toxicity.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "labeling",
        "Provide the dose reduction scheme.",
        "The first dose reduction is to 100 mg once daily and the second to 50 mg once daily. "
        "Examplinib is permanently discontinued in patients unable to tolerate 50 mg once daily.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "risk_management",
        "Describe the post-authorisation safety study.",
        "The post-authorisation safety study EXM-PASS-01 will characterise hepatotoxicity in "
        "routine practice and enrol approximately 600 patients across 8 European countries.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "quality",
        "Describe the drug substance manufacturing process.",
        "Examplinib hydrochloride is made by a five-step convergent synthesis at Site B, with a "
        "commercial batch size of 100 kg. The final crystallisation produces polymorphic Form "
        "II.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "quality",
        "Provide the specification for impurity EXM-IMP-A.",
        "Impurity EXM-IMP-A is controlled at not more than 0.15% by HPLC; any unspecified "
        "impurity is limited to not more than 0.10% and total impurities to not more than 0.8%.",
    ),
    (
        "PMDA",
        "JP",
        "2025-10-21",
        "efficacy",
        "Describe efficacy in patients with brain metastases.",
        "PFS benefit was consistent in patients with baseline brain metastases (HR 0.52). The "
        "intracranial ORR in patients with measurable brain lesions (n=23) was 34.8%.",
    ),
    (
        "Swissmedic",
        "CH",
        "2026-03-18",
        "efficacy",
        "Present overall survival data.",
        "Overall survival data were immature at the primary analysis, with 41% of required "
        "events; the hazard ratio was 0.79 (95% CI 0.59 to 1.06).",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "efficacy",
        "Describe the duration of response.",
        "The median duration of response was 11.1 months (95% CI 9.0 to 13.8) with examplinib "
        "and 5.6 months with docetaxel.",
    ),
    (
        "Health Canada",
        "CA",
        "2025-11-05",
        "efficacy",
        "Describe the supportive Phase 2 study.",
        "Single-arm Phase 2 Study EXM-201 in 96 patients showed an ORR of 39.6% and a median "
        "duration of response of 10.4 months.",
    ),
    (
        "EMA",
        "EU",
        "2025-09-02",
        "safety",
        "List the most common adverse reactions.",
        "The most common adverse events were diarrhoea (48.6%), ALT increased (37.3%), AST "
        "increased (33.0%), rash (29.2%), fatigue (27.4%) and nausea (22.2%).",
    ),
    (
        "TGA",
        "AU",
        "2026-01-12",
        "safety",
        "Discuss use in pregnancy.",
        "There are no data on use in pregnant women. Based on animal studies, examplinib may "
        "cause embryo-fetal harm.",
    ),
    (
        "FDA",
        "US",
        "2025-08-14",
        "quality",
        "Summarise the process validation.",
        "Three consecutive PPQ batches were manufactured at Site B; all met the specification "
        "and critical process parameters stayed within proven acceptable ranges.",
    ),
    (
        "MHRA",
        "UK",
        "2026-02-03",
        "safety",
        "Provide the number of fatal adverse events.",
        "Fatal adverse events occurred in 2.4% of patients (5 of 212) in EXM-301.",
    ),
    (
        "PMDA",
        "JP",
        "2025-10-21",
        "efficacy",
        "Describe the results in Asian patients.",
        "In Asian patients (28.8% of the ITT population) the PFS hazard ratio was 0.45, "
        "consistent with the overall population.",
    ),
    (
        "Swissmedic",
        "CH",
        "2026-03-18",
        "clinical_pharmacology",
        "Is a dose adjustment needed in renal impairment?",
        "No dose adjustment is needed for mild or moderate renal impairment (creatinine "
        "clearance 30 to 89 mL/min). Data in severe renal impairment are not available.",
    ),
]

COUNTRY_CONTRADICTIONS = [
    {
        "id": "C-CTRY-1",
        "metric": "Confirmed ORR by BICR, ITT, EXM-301",
        "data_cutoff": "31 March 2025",
        "statements": [
            {"regulator": "FDA", "value": "42.0%"},
            {"regulator": "EMA", "value": "44.0%"},
        ],
        "severity": "major",
    },
    {
        "id": "C-CTRY-2",
        "metric": "Grade 3 or higher hepatotoxicity, EXM-301 (n=212)",
        "data_cutoff": "31 March 2025",
        "statements": [
            {"regulator": "FDA", "value": "6.1%"},
            {"regulator": "Health Canada", "value": "4.8%"},
        ],
        "severity": "major",
    },
    {
        "id": "C-CTRY-3",
        "metric": "Tablet shelf life",
        "statements": [
            {"regulator": "EMA", "value": "24 months"},
            {"regulator": "TGA", "value": "36 months"},
        ],
        "severity": "major",
    },
    {
        "id": "C-CTRY-4",
        "metric": "Median PFS by BICR, EXM-301",
        "data_cutoff": "31 March 2025",
        "statements": [
            {"regulator": "FDA", "value": "9.2 months"},
            {"regulator": "PMDA", "value": "9.6 months"},
        ],
        "severity": "major",
    },
]

COUNTRY_NOT_CONTRADICTIONS = [
    {
        "note": "MHRA was told ORR 43.1% at the updated 30 September 2025 cutoff; FDA was told "
        "42.0% at the 31 March 2025 cutoff. Different data cutoffs: not a conflict.",
        "regulators": ["MHRA", "FDA"],
    },
]

# ---- Labelled search questions ---------------------------------------------------------
# Relevance labels: the document title and a phrase that must appear in a relevant passage.
# Used to measure recall@10 (Phase 6). Past questions and answerable letter questions are
# labelled too (see make_synthetic.py).

EXTRA_SEARCH_QUESTIONS = [
    (
        "What was the median follow-up in EXM-301?",
        "EXM-301 Clinical Study Report Synopsis",
        "Median follow-up was 14.8 months",
    ),
    (
        "How many sites and countries took part in the pivotal trial?",
        "EXM-301 Clinical Study Report Synopsis",
        "118 sites in 14 countries",
    ),
    (
        "What is the time to maximum concentration of examplinib?",
        "EXM-301 Clinical Study Report Synopsis",
        "Tmax) was 4 hours",
    ),
    (
        "Which patients were excluded for QTcF?",
        "EXM-301 Clinical Study Report Synopsis",
        "QTcF above 470 ms",
    ),
    (
        "What proportion of patients were never smokers?",
        "EXM-301 Clinical Study Report Synopsis",
        "Never smoker",
    ),
    (
        "How often did dose interruptions occur?",
        "Summary of Clinical Safety",
        "Dose interruptions occurred in 43.4%",
    ),
    (
        "What was the median duration of exposure to examplinib?",
        "Summary of Clinical Safety",
        "Median duration of exposure was 8.3 months",
    ),
    (
        "What is the acceptance criterion for water content of the drug substance?",
        "Drug Substance Specification and Stability",
        "Karl Fischer",
    ),
    ("What were the yields of the PPQ batches?", "Process Validation Report", "Yield (%)"),
    (
        "What drying temperature limit applies to the drug substance?",
        "Process Validation Report",
        "drying temperature",
    ),
    (
        "What is the dissolution result for batch EXM-B0023?",
        "Certificate of Analysis EXM-B0023",
        "Dissolution (30 min)",
    ),
    (
        "Which long-term pharmacovigilance information is missing?",
        "Risk Management Plan",
        "long-term safety beyond 24 months",
    ),
    (
        "How prevalent are KRX-7 mutations in NSCLC?",
        "Module 2.5 Clinical Overview",
        "approximately 4% of patients",
    ),
    (
        "Which tablet strengths are available?",
        "Examplinib Prescribing Information",
        "Tablets of 50 mg and 100 mg",
    ),
]

# Where answerable letter and past questions find their evidence: (document title, phrase).
EVIDENCE = {
    "Provide the confirmed objective response rate by blinded": (
        "EXM-301 Clinical Study Report Synopsis",
        "the confirmed ORR by BICR was 42.0%",
    ),
    "Clarify the incidence of Grade 3 or higher hepatotoxicity": (
        "Summary of Clinical Safety",
        "Grade 3 or higher hepatotoxicity occurred in 6.1%",
    ),
    "Describe the effect of strong CYP3A4 inhibitors": (
        "EXM-301 Clinical Study Report Synopsis",
        "itraconazole",
    ),
    "Provide the long-term stability data supporting": (
        "Drug Substance Specification and Stability",
        "shelf life of 24 months",
    ),
    "Confirm the recommended dosage and the dose reduction": (
        "Examplinib Prescribing Information",
        "First dose reduction",
    ),
    "The applicant should justify the clinical relevance": (
        "EXM-301 Clinical Study Report Synopsis",
        "Overall survival data were immature",
    ),
    "Please discuss the risk of interstitial lung disease": (
        "Summary of Clinical Safety",
        "Interstitial lung disease or pneumonitis occurred in 1.4%",
    ),
    "Please describe the additional pharmacovigilance": ("Risk Management Plan", "EXM-PASS-01"),
    "Please state the commercial batch size": (
        "Process Validation Report",
        "commercial batch size of 120 kg",
    ),
    "Please justify the specification limit for impurity": (
        "Drug Substance Specification and Stability",
        "Impurity EXM-IMP-A",
    ),
    "Explain the efficacy of examplinib in Asian patients": (
        "EXM-301 Clinical Study Report Synopsis",
        "Asian patients (HR 0.45)",
    ),
    "Explain whether food affects the exposure": (
        "EXM-301 Clinical Study Report Synopsis",
        "A high-fat meal increased AUC by 18%",
    ),
    "Provide the incidence of adverse events leading": (
        "Summary of Clinical Safety",
        "permanent discontinuation occurred in 8.5%",
    ),
    "Explain the median duration of response": (
        "EXM-301 Clinical Study Report Synopsis",
        "Median DoR",
    ),
    "Provide the polymorphic form of the drug substance": (
        "Drug Substance Specification and Stability",
        "Form II",
    ),
}

PAST_EVIDENCE = [
    ("EXM-301 Clinical Study Report Synopsis", "the confirmed ORR by BICR was 42.0%"),
    ("EXM-301 Clinical Study Report Synopsis", "the confirmed ORR by BICR was 42.0%"),
    ("EXM-301 Clinical Study Report Synopsis", "Median PFS by BICR was 9.2 months"),
    ("EXM-301 Clinical Study Report Synopsis", "Median PFS by BICR was 9.2 months"),
    ("Summary of Clinical Safety", "Grade 3 or higher hepatotoxicity occurred in 6.1%"),
    ("Summary of Clinical Safety", "Grade 3 or higher hepatotoxicity occurred in 6.1%"),
    ("Drug Substance Specification and Stability", "shelf life of 24 months"),
    ("Drug Substance Specification and Stability", "shelf life of 24 months"),
    ("EXM-301 Clinical Study Report Synopsis", "the confirmed ORR by BICR was 42.0%"),
    ("EXM-301 Clinical Study Report Synopsis", "A high-fat meal increased AUC by 18%"),
    ("EXM-301 Clinical Study Report Synopsis", "itraconazole"),
    ("EXM-301 Clinical Study Report Synopsis", "half-life was 31 hours"),
    ("Summary of Clinical Safety", "Interstitial lung disease or pneumonitis occurred in 1.4%"),
    ("Summary of Clinical Safety", "QTcF increase above 500 ms occurred in 2.8%"),
    ("Summary of Clinical Safety", "permanent discontinuation occurred in 8.5%"),
    ("Examplinib Prescribing Information", "150 mg orally once daily"),
    ("Examplinib Prescribing Information", "First dose reduction"),
    ("Risk Management Plan", "EXM-PASS-01"),
    (
        "Drug Substance Specification and Stability",
        "commercial batch size of drug substance is 100 kg",
    ),
    ("Drug Substance Specification and Stability", "Impurity EXM-IMP-A"),
    ("EXM-301 Clinical Study Report Synopsis", "brain metastases (HR 0.52)"),
    ("EXM-301 Clinical Study Report Synopsis", "Overall survival data were immature"),
    ("EXM-301 Clinical Study Report Synopsis", "Median DoR"),
    ("Module 2.5 Clinical Overview", "EXM-201"),
    ("Summary of Clinical Safety", "Diarrhoea"),
    ("Summary of Clinical Safety", "embryo-fetal harm"),
    ("Process Validation Report", "process performance qualification (PPQ) batches"),
    ("Summary of Clinical Safety", "Fatal adverse events occurred in 2.4%"),
    ("EXM-301 Clinical Study Report Synopsis", "Asian patients (HR 0.45)"),
    (
        "Module 2.5 Clinical Overview",
        "No dose adjustment is needed for mild or moderate renal impairment",
    ),
]
