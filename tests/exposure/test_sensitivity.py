"""Phase 2 F sensitivity of exposure (cri.exposure.sensitivity)."""

import pandas as pd
import pytest

from cri.exposure.sensitivity import (
    HIGH_LEVEL,
    _weights,
    random_weights,
    ranges,
    run,
    with_radius,
)

Q = pd.Timestamp("2026-03-31")


def test_with_radius_applies_distance_and_grade():
    c = pd.DataFrame({"track_dist_km": [40, 120, 40], "grade_closest": ["CS", "CS", "D"]})
    assert with_radius(c, 50, "CS").within_radius.tolist() == [True, False, False]
    assert with_radius(c, 150, "CS").within_radius.tolist() == [True, True, False]


def test_weight_sets():
    base = {"flood": {"a": 0.6, "b": 0.4}, "cyclone": {"c": 1.0}}
    assert _weights(base, "equal") == {"flood": {"a": 1.0, "b": 1.0}, "cyclone": {"c": 1.0}}
    assert _weights(base, {"flood": {"a": 1.0}})["flood"] == {"a": 1.0}
    draws = random_weights(base, 3, 20, seed=1)
    assert len(draws) == 3 and all(sum(d["flood"].values()) == pytest.approx(1, abs=1e-3)
                                   for d in draws)
    assert draws == random_weights(base, 3, 20, seed=1)       # fixed seed, same draws


def _panel():
    rows = [{"district_id": d, "quarter_end": Q, "bank_group": "all", "measure": "credit",
             "sector": "all", "amount_cr": a, "series_break": False}
            for d, a in [(1, 60.0), (2, 30.0), (3, 10.0)]]
    return pd.DataFrame(rows)


def _scores(tiers):
    return pd.DataFrame({"district_id": [1, 2, 3], "hazard_type": "flood",
                         "score": [0.9, 0.5, 0.1], "tier": tiers})


def test_run_and_ranges():
    variants = {("baseline", "weighted"): _scores([4, 2, 1]),
                ("tier_cutoffs", "x"): _scores([4, 3, 1])}
    master = pd.DataFrame({"district_id": [1, 2, 3], "state": "S",
                           "split_flag": [True, False, False]})
    cfg = {"high_tiers": [3, 4], "metro_hq": [1],
           "sensitivity": {"drop_districts": ["split_flag", "metro_hq"]}}
    s = run(_panel(), None, variants, master, cfg)
    hi = s[s.level == HIGH_LEVEL].set_index("variant").share
    assert hi["weighted"] == pytest.approx(0.6) and hi["x"] == pytest.approx(0.9)
    assert hi["split_flag"] == pytest.approx(0.0)              # district 1 dropped
    r = ranges(s)
    top = r[r.tier == 0].iloc[0]
    assert (top.share_credit, top.share_low, top.share_high) == pytest.approx((0.6, 0.0, 0.9))
    assert top.n_variants == 4 and set(r.tier) == {0, 1, 2, 4}
