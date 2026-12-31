"""Illustrative rows for the two results that are not built yet, so the layout of the event
explorer and the stress test can be reviewed before Phase 3 and Phase 4 land.

These numbers are made up. They follow the C5 columns, carry data_version "illustration",
and the pages only draw them after the reader switches the preview on; every figure drawn
from them is watermarked (figures.watermark) and sits under a warning. They are never
written to disk and never reach the API.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

VERSION = "illustration"


def effects(event_id: str, outcome: str, estimator: str = "callaway_santanna") -> pd.DataFrame:
    """Per-quarter estimates from -8 to 8 plus a pooled 0 to 3 window: flat before the
    event, a dip after it, intervals widening with the horizon."""
    rng = np.random.default_rng(abs(hash((event_id, outcome))) % 2**32)
    q = np.arange(-8, 9)
    est = np.where(q < 0, rng.normal(0, 0.004, q.size),
                   -0.012 * np.exp(-q / 4) + rng.normal(0, 0.003, q.size))
    half = 0.012 + 0.0012 * np.abs(q)
    rows = pd.DataFrame({"window_start": q, "window_end": q, "estimate": est,
                         "ci_low": est - half, "ci_high": est + half})
    pooled = rows[(rows.window_start >= 0) & (rows.window_start <= 3)]
    rows = pd.concat([rows, pd.DataFrame([{
        "window_start": 0, "window_end": 3, "estimate": pooled.estimate.mean(),
        "ci_low": pooled.estimate.mean() - 0.016, "ci_high": pooled.estimate.mean() + 0.016}])],
        ignore_index=True)
    return rows.assign(event_id=event_id, estimator=estimator, outcome=outcome,
                       bank_group="all", sector="all", ci_level=0.95, n_treated=12,
                       n_control=48, pre_trend_p=0.62, primary=False, code_version=VERSION,
                       data_version=VERSION)


def stress(scenario_id: str, hypothetical: bool, metric: str = "d_credit") -> pd.DataFrame:
    """A median and 90% interval per bank group and horizon, with a variance split."""
    rng = np.random.default_rng(abs(hash((scenario_id, metric))) % 2**32)
    groups = ["all", "public", "private", "rrb"]
    rows = []
    for h, scale in [("q0_3", 1.0), ("q4_7", 0.7), ("q8_11", 0.4)]:
        for g, gs in zip(groups, [1.0, 1.2, 0.8, 1.9], strict=True):
            med = -0.6 * scale * gs + rng.normal(0, 0.05)
            w = (0.9 + 0.5 * gs) * (1.3 - 0.2 * scale)
            shares = rng.dirichlet([6, 2, 2, 1 if hypothetical else 0.01])
            rows.append({"scenario_id": scenario_id, "hypothetical": hypothetical,
                         "bank_group": g, "metric": metric, "horizon": h, "unit": "pct",
                         "median": med, "lower": med - w, "upper": med + 0.8 * w,
                         "interval_level": 0.9, "var_share_effect": shares[0],
                         "var_share_hazard": shares[1], "var_share_exposure": shares[2],
                         "var_share_generator": shares[3], "code_version": VERSION,
                         "data_version": VERSION})
    return pd.DataFrame(rows)
