"""Phase 2 E route 1, bank-group exposure (cri.exposure.bank_group), on a synthetic state."""

import pandas as pd
import pytest

from cri.exposure.bank_group import allocate, bounds, build_panel, group_shares

Q = pd.Timestamp("2026-03-31")


def _occ():
    """Two districts in one state: A farms, B lends personal loans; C's split is unusable."""
    rows = []
    for d, agri, pers, total in [("A", 80.0, 20.0, 100.0), ("B", 10.0, 90.0, 100.0),
                                 ("C", 5.0, 5.0, 50.0)]:
        for o, a in [("agriculture", agri), ("personal", pers), ("total", total)]:
            rows.append({"quarter_end": Q, "rbi_state": "S", "rbi_district": d,
                         "occupation": o, "accounts": 1.0, "amount_cr": a})
    return pd.DataFrame(rows)


def _sbg():
    """State S: RRBs hold half of farm credit and none of personal credit."""
    rows = []
    for o, rrb, pub in [("agriculture", 47.5, 47.5), ("personal", 0.0, 115.0),
                        ("total", 72.5, 177.5)]:
        rows += [{"quarter_end": Q, "rbi_state": "S", "occupation": o, "bank_group": "rrb",
                  "amount_cr": rrb},
                 {"quarter_end": Q, "rbi_state": "S", "occupation": o, "bank_group": "public",
                  "amount_cr": pub},
                 {"quarter_end": Q, "rbi_state": "S", "occupation": o, "bank_group": "all",
                  "amount_cr": rrb + pub}]
    return pd.DataFrame(rows)


def test_state_occupation_follows_the_district_mix():
    a = allocate(_occ(), group_shares(_sbg()), "state_occupation")
    a = a[a.sector == "all"].set_index(["rbi_district", "bank_group"]).amount_cr
    assert a[("A", "rrb")] == pytest.approx(40.0)          # half of 80 farm credit
    assert a[("B", "rrb")] == pytest.approx(5.0)
    assert a[("C", "rrb")] == pytest.approx(50 * 72.5 / 250)  # unusable split: state total
    assert a[("A", "all")] == pytest.approx(100.0)


def test_state_total_ignores_occupation():
    a = allocate(_occ(), group_shares(_sbg()), "state_total").set_index(
        ["rbi_district", "bank_group"]).amount_cr
    assert a[("A", "rrb")] == pytest.approx(a[("B", "rrb")])


def _xw():
    return pd.DataFrame({"rbi_name": ["A", "B", "C"], "rbi_state": "S",
                         "valid_from": pd.Timestamp("2002-03-31"), "valid_to": pd.NaT,
                         "district_id": [1, 2, 3], "weight": 1.0, "match_type": "exact"})


def test_panel_and_bounds():
    master = pd.DataFrame({"district_id": [1, 2, 3], "state": "S", "split_flag": False})
    p = build_panel(_occ(), _sbg(), _xw(), master)
    assert set(p.route) == {"group_state_occupation", "group_state_total"}
    assert (p.basis == "utilisation").all()
    scores = pd.DataFrame({"district_id": [1, 2, 3], "score_version": "weighted",
                           "hazard_type": "flood", "score": [0.9, 0.1, 0.1],
                           "tier": [4, 1, 1]})
    b = bounds(p, scores, master, [3, 4]).set_index("bank_group")
    rrb = b.loc["rrb"]
    assert rrb.share_state_occupation == pytest.approx(40 / (40 + 5 + 14.5))
    # RRB credit 59.5 could all sit in district 1 (100) or all outside it (150)
    assert rrb.share_low == pytest.approx(0.0) and rrb.share_high == pytest.approx(1.0)
    assert b.loc["all"].share_low == pytest.approx(b.loc["all"].share_high)
    assert rrb.share_low <= rrb.share_state_total <= rrb.share_high
