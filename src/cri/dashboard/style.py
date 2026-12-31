"""Colours, names and number formats shared by every page, so the dashboard reads as one
system and matches the figures of Report 1 (cri.exposure.report1)."""

from __future__ import annotations

import math

# Ink and surfaces (the same as Report 1)
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
BASELINE, MUTED = "#c2c2c2", "#d9d8d4"
ACCENT = "#1c5cab"

# Hazard tiers 1-4: one hue, light to dark (validated as an ordinal ramp)
TIER_RAMP = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
TIER_NAMES = {1: "Low", 2: "Medium", 3: "High", 4: "Very high"}
NO_DATA = "#e9e8e4"

# Hazard types (validated as a three-slot categorical set; text never uses them)
HAZARD_COLORS = {"flood": "#2a78d6", "cyclone": "#eb6834", "combined": "#1baf7a"}
HAZARD_NAMES = {"flood": "Flood", "cyclone": "Cyclone", "combined": "Combined"}

SCORE_VERSIONS = {"weighted": "Weighted", "rank_avg": "Rank average", "pca": "PCA",
                  "susceptibility": "Susceptibility model"}
SCORE_HELP = {
    "weighted": "Indicators combined with the weights in configs/hazard.yaml (the version "
                "Report 1 uses).",
    "rank_avg": "Average of each indicator's percentile rank, every indicator weighted equally.",
    "pca": "First principal component of the indicators.",
    "susceptibility": "Flood only: the Phase 2 C susceptibility model's predicted probability.",
}

MEASURES = {"credit": "Credit", "deposits": "Deposits"}
BANK_GROUPS = {"all": "All scheduled commercial banks", "public": "Public sector banks",
               "sbi": "SBI and associates",
               "nationalised": "Nationalised banks", "private": "Private banks",
               "foreign": "Foreign banks", "rrb": "Regional rural banks",
               "sfb": "Small finance banks", "payments": "Payments banks"}
SECTORS = {"all": "All sectors", "agriculture": "Agriculture", "industry": "Industry",
           "services": "Services", "personal": "Personal loans", "other": "Other"}

# Event roles on the event map
ROLE_COLORS = {"Heavily treated": "#b8461a", "Treated": "#f29b6c",
               "Excluded buffer": "#c9c8c3", "Candidate control": "#cfe0f6"}
ROLE_HELP = {
    "Heavily treated": "Above the heavy-treatment threshold in configs/events.yaml.",
    "Treated": "Hit by the event under the pre-registered treatment rule.",
    "Excluded buffer": "Near the footprint; kept out of the control pool so spillovers do "
                       "not contaminate the comparison.",
    "Candidate control": "Eligible as a control. Phase 3 picks the matched controls from "
                         "these.",
}

OUTCOMES = {"log_credit": "Credit (log)", "log_deposits": "Deposits (log)",
            "cd_ratio": "Credit-deposit ratio", "credit_growth": "Credit growth",
            "deposit_growth": "Deposit growth"}
ESTIMATORS = {"callaway_santanna": "Callaway and Sant'Anna", "sun_abraham": "Sun and Abraham",
              "did_imputation": "Imputation (Borusyak et al.)", "twfe": "Two-way fixed effects",
              "synthetic_did": "Synthetic DiD", "local_projection": "Local projection",
              "causal_forest": "Causal forest"}

SCENARIO_TYPES = {"replay": "Replay", "shifted": "Shifted", "scaled": "Scaled",
                  "compound": "Compound", "generated": "Generated"}
METRICS = {"d_credit": "Change in credit", "d_deposits": "Change in deposits",
           "d_cd_ratio": "Change in credit-deposit ratio"}
HORIZONS = {"q0_3": "Quarters 0-3", "q4_7": "Quarters 4-7", "q8_11": "Quarters 8-11"}
UNITS = {"pct": "%", "pp": " pp", "crore": " crore"}
# Variance sources, in the default categorical order (validated adjacent pairs)
VAR_SOURCES = {"var_share_effect": ("Measured effect", "#257de0"),
               "var_share_hazard": ("Hazard footprint", "#f47230"),
               "var_share_exposure": ("Exposure", "#00b894"),
               "var_share_generator": ("Event generator", "#f2a600")}

CAVEAT = ("Credit and deposits are not defaults, and a loan is counted where it is booked, "
          "which is not always where the borrower is.")


def pct(x: float | None, digits: int = 0) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    return f"{100 * x:.{digits}f}%"


def pct_range(lo: float | None, hi: float | None) -> str:
    """'36-42%', or '38%' when the two round to the same figure."""
    a, b = pct(lo), pct(hi)
    return a if a == b else f"{a[:-1]}-{b}"


def crore(x: float | None) -> str:
    """Rupees crore in the Indian convention: lakh crore above 1e5."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    if abs(x) >= 1e5:
        return f"₹{x / 1e5:,.1f} lakh crore"
    return f"₹{x:,.0f} crore"


def tier_label(t) -> str:
    try:
        return TIER_NAMES[int(t)]
    except (TypeError, ValueError, KeyError):
        return "No score"
