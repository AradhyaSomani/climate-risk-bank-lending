"""The dashboard's computations: exposure shares and ranges, event roles, the map layer,
the illustrative rows and the figure rules (intervals, watermark, hypothetical label)."""

import pandas as pd
import pytest

from cri.dashboard import data, layers, preview

pytest.importorskip("plotly")
from cri.dashboard import figures  # noqa: E402


def toy_panel():
    rows = []
    for q in ["2025-03-31", "2026-03-31"]:
        for d, amt in [(1, 60.0), (2, 30.0), (3, 10.0)]:
            for m in ["credit", "deposits"]:
                rows.append({"district_id": d, "quarter_end": pd.Timestamp(q),
                             "bank_group": "all", "measure": m, "sector": "all",
                             "amount_cr": amt, "series_break": False})
    return pd.DataFrame(rows)


def toy_scores():
    tiers = {"weighted": {1: 4, 2: 1, 3: 3}, "rank_avg": {1: 3, 2: 1, 3: 1},
             "pca": {1: 1, 2: 4, 3: 1}}
    return pd.DataFrame([{"district_id": d, "score_version": v, "hazard_type": "combined",
                          "score": t / 4, "tier": t}
                         for v, m in tiers.items() for d, t in m.items()])


def test_tier_shares_and_version_range():
    t = data.tier_shares(toy_panel(), toy_scores())
    hs = data.high_share(t, [3, 4])
    q = hs[(hs.quarter_end == "2026-03-31") & (hs.measure == "credit")].set_index(
        "score_version").share
    assert q["weighted"] == pytest.approx(0.7)  # districts 1 and 3
    assert q["rank_avg"] == pytest.approx(0.6)
    assert q["pca"] == pytest.approx(0.3)
    r = data.version_range(hs[hs.measure == "credit"])
    assert r.low.iloc[-1] == pytest.approx(0.3) and r.high.iloc[-1] == pytest.approx(0.7)


def test_tier_shares_without_districts():
    t = data.tier_shares(toy_panel(), toy_scores(), exclude=[1])
    hs = data.high_share(t, [3, 4])
    w = hs[(hs.score_version == "weighted") & (hs.measure == "credit")].share
    assert w.iloc[-1] == pytest.approx(0.25)  # district 3 of districts 2 and 3


def test_sensitivity_range_reads_tier_zero_rows():
    expo = pd.DataFrame([
        {"quarter_end": "2026-03-31", "bank_group": "all", "measure": "credit",
         "sector": "all", "basis": "sanction", "route": "all_banks",
         "hazard_type": "combined", "tier": 0, "share_credit": 0.56, "share_low": 0.47,
         "share_high": 0.63, "n_variants": 31},
        {"quarter_end": "2026-03-31", "bank_group": "all", "measure": "credit",
         "sector": "all", "basis": "sanction", "route": "all_banks",
         "hazard_type": "combined", "tier": 3, "share_credit": 0.3, "share_low": 0.2,
         "share_high": 0.4, "n_variants": 31}])
    r = data.sensitivity_range(expo, "credit", "combined")
    assert len(r) == 1 and r.low.iloc[0] == 0.47 and r.n_variants.iloc[0] == 31
    assert data.sensitivity_range(expo, "deposits", "combined") is None
    assert data.sensitivity_range(None, "credit", "combined") is None


def test_bank_group_bounds_latest_march():
    b = pd.DataFrame([
        {"quarter_end": q, "bank_group": g, "share_state_occupation": s, "share_low": lo,
         "share_high": hi, "score_version": "weighted", "hazard_type": "combined"}
        for q in ["2025-03-31", "2026-03-31"]
        for g, s, lo, hi in [("rrb", 0.47, 0.06, 0.86), ("public", 0.55, 0.39, 0.69)]])
    out = data.bank_group_bounds(b, "combined", "weighted", "2025-12-31")
    assert set(out.quarter_end) == {pd.Timestamp("2025-03-31")}
    rrb = out.set_index("bank_group").loc["rrb"]
    assert rrb.low <= rrb.share <= rrb.high


def test_event_roles():
    master = pd.DataFrame({"district_id": [1, 2, 3, 4], "name": list("abcd"),
                           "state": ["S"] * 4})
    ed = pd.DataFrame({"event_id": ["E"] * 3, "district_id": [1, 2, 3],
                       "treated": [True, True, False], "heavily_treated": [True, False, False],
                       "excluded": [False, False, True]})
    r = data.event_districts("E", ed, master).set_index("district_id").role
    assert r.to_dict() == {1: "Heavily treated", 2: "Treated", 3: "Excluded buffer",
                           4: "Candidate control"}


def test_results_never_come_from_samples():
    for name in data.RESULTS:
        assert data.read(name, kind="sample") is None
    assert data.result_status(None) == "pending"
    assert data.result_status(pd.DataFrame({"a": [1]})) == "published"


def test_sample_layer_and_bounds():
    g = layers.sample_layer()
    ids = [f["properties"]["district_id"] for f in g["features"]]
    assert ids and all(f["geometry"]["type"].endswith("Polygon") for f in g["features"])
    minx, miny, maxx, maxy = layers.bounds(g, ids[:1])
    assert minx < maxx and miny < maxy
    assert layers.bounds(g, [-1]) is None


def test_preview_rows_keep_the_interval_rule():
    e = preview.effects("FL-X", "log_credit")
    assert ((e.ci_low <= e.estimate) & (e.estimate <= e.ci_high)).all()
    assert set(e.data_version) == {"illustration"}
    s = preview.stress("scaled-X", True)
    assert ((s.lower <= s["median"]) & (s["median"] <= s.upper)).all()
    shares = s[[c for c in s.columns if c.startswith("var_share_")]].sum(axis=1)
    assert shares.round(6).eq(1).all()


def test_figures_rules():
    fig = figures.watermark(figures.event_study(preview.effects("FL-X", "log_credit")))
    assert any("NOT A RESULT" in (a.text or "") for a in fig.layout.annotations)
    s = preview.stress("scaled-X", True)
    fig = figures.stress_intervals(s[s.metric == "d_credit"], "pct")
    pts = [t for t in fig.data if t.mode == "markers"]
    assert pts and all(t.error_x.array is not None for t in pts)  # never a bare median

    g = layers.sample_layer()
    ids = [f["properties"]["district_id"] for f in g["features"]]
    d = pd.DataFrame({"district_id": ids, "name": "x", "state": "y",
                      "intensity": [0.2] + [None] * (len(ids) - 1),
                      "beyond_observed": False})
    hypo = figures.footprint_map(g, d, "Flooded share", hypothetical=True)
    real = figures.footprint_map(g, d, "Flooded share", hypothetical=False)
    assert any("HYPOTHETICAL" in (a.text or "") for a in hypo.layout.annotations)
    assert not any("HYPOTHETICAL" in (a.text or "") for a in real.layout.annotations)
