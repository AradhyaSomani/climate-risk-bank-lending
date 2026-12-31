"""Phase 2 F: how much the exposure shares move when the hazard score or the data change.

Each variant changes one thing against the baseline (the `weighted` score built with
configs/hazard.yaml as it is) and recomputes the tier shares of cri.exposure.district_exposure
and cri.exposure.bank_group. The variants, fixed in configs/exposure.yaml (`sensitivity`)
before looking at any outcome:

- `score_version`: the rank-average and principal-component scores instead of the weighted one;
- `weights`: named weight sets (equal, frequency only, flood without terrain) and random
  weights drawn around the baseline (Dirichlet);
- `tier_cutoffs`: other percentile cut-offs for the tiers;
- `cyclone_radius_km`: the distance from the track within which a district counts as hit;
- `flood_event_hit_share`: the flooded share above which a district counts as flooded in an
  event;
- `drop_districts`: without the districts the crosswalk splits (`split_flag`), or without the
  six credit centres (`metro_hq`, docs/00_location_basis.md);
- `allocation` (bank groups only): the state-total route instead of the state-occupation one.

Two panels are scored: the quarterly all-bank panel (credit and deposits, place of sanction)
and the annual bank-group panel (credit, place of utilisation, cri.exposure.bank_group).

Outputs (data/processed):

- `exposure_sensitivity.parquet`: one row per variant, quarter, bank group, measure, sector,
  basis, hazard type and tier, with the share; `level` names the tier (low, medium, high,
  very_high), and `high_and_above` rows add the high tiers together.
- `exposure.parquet`: per the same keys without the variant, the baseline share
  (`share_credit`, the share of the measure) and the lowest and highest across all variants
  (`share_low`, `share_high`): the warehouse and API `exposure` table (src/cri/db/schema.sql),
  for the dashboard to show a range instead of one number. `tier` 0 is the high tiers
  together.
- `docs/eval_reports/exposure_sensitivity.md`: the latest quarter in one page.

    python -m cri.exposure.sensitivity
"""

from __future__ import annotations

import argparse
import copy
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from cri import config
from cri.exposure.bank_group import PANEL_FILE as BANK_GROUP_PANEL
from cri.exposure.bank_group import ROUTES
from cri.exposure.district_exposure import by_tier
from cri.hazard import indicators, score
from cri.ingest.imd_tracks import grade_rank

log = logging.getLogger(__name__)

OUT_FILE = "exposure_sensitivity.parquet"
RANGE_FILE = "exposure.parquet"  # the warehouse and API `exposure` table
REPORT = Path("docs/eval_reports/exposure_sensitivity.md")
BASELINE = ("baseline", "weighted")
KEYS = ["quarter_end", "bank_group", "measure", "sector", "basis", "route", "hazard_type"]
LEVELS = {1: "low", 2: "medium", 3: "high", 4: "very_high"}
HIGH_LEVEL = "high_and_above"  # the high tiers (configs/exposure.yaml high_tiers) together


# ---------------------------------------------------------------------------- hazard variants

def _scores(ind: pd.DataFrame, score_cfg: dict, version: str = "weighted") -> pd.DataFrame:
    s, _ = score.compute(ind, score_cfg)
    return s[s.score_version == version][["district_id", "hazard_type", "score", "tier"]]


def _weights(base: dict, spec) -> dict:
    """A named weight set: 'equal', or {hazard: {indicator: weight}} replacing those hazards."""
    out = copy.deepcopy(base)
    if spec == "equal":
        return {hz: {k: 1.0 for k in w} for hz, w in base.items()}
    for hz, w in spec.items():
        out[hz] = dict(w)
    return out


def random_weights(base: dict, draws: int, concentration: float, seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(draws):
        w = {}
        for hz, ws in base.items():
            keys = list(ws)
            alpha = concentration * np.asarray([ws[k] for k in keys]) / sum(ws.values())
            w[hz] = dict(zip(keys, rng.dirichlet(alpha).round(4).tolist(), strict=True))
        out.append(w)
    return out


def with_radius(cyclone: pd.DataFrame, radius_km: float, min_grade: str) -> pd.DataFrame:
    """The footprint table with `within_radius` recomputed for another radius (the table keeps
    districts up to `max_report_km` from the track, so any smaller radius can be applied)."""
    c = cyclone.copy()
    c["within_radius"] = (c.track_dist_km <= radius_km) & (
        c.grade_closest.map(grade_rank) >= grade_rank(min_grade))
    return c


def hazard_variants(inputs: dict, district_ids, hz: dict, sens: dict
                    ) -> dict[tuple[str, str], pd.DataFrame]:
    """(family, variant) -> scores (district_id, hazard_type, score, tier)."""
    ind = indicators.compute(district_ids=district_ids, hz=hz, **inputs)
    sc = hz["score"]
    out = {BASELINE: _scores(ind, sc)}
    for v in sens.get("score_versions", []):
        out[("score_version", v)] = _scores(ind, sc, v)
    for name, spec in (sens.get("weights") or {}).items():
        out[("weights", name)] = _scores(ind, {**sc, "weights": _weights(sc["weights"], spec)})
    rw = sens.get("random_weights")
    if rw:
        for i, w in enumerate(random_weights(sc["weights"], rw["draws"], rw["concentration"],
                                             rw["seed"]), start=1):
            out[("weights", f"random_{i:02d}")] = _scores(ind, {**sc, "weights": w})
    for cut in sens.get("tier_cutoffs", []):
        out[("tier_cutoffs", "-".join(f"{c:.2f}" for c in cut))] = _scores(
            ind, {**sc, "tier_cutoffs": list(cut)})
    for r in sens.get("cyclone_radius_km", []):
        h = copy.deepcopy(hz)
        h["cyclone"]["radius_km"] = r
        inp = {**inputs, "cyclone": with_radius(inputs["cyclone"], r, h["cyclone"]["min_grade"])}
        out[("cyclone_radius_km", str(r))] = _scores(
            indicators.compute(district_ids=district_ids, hz=h, **inp), sc)
    for s in sens.get("flood_event_hit_share", []):
        h = copy.deepcopy(hz)
        h["flood"]["event_hit_share"] = s
        out[("flood_event_hit_share", str(s))] = _scores(
            indicators.compute(district_ids=district_ids, hz=h, **inputs), sc)
    return out


# ---------------------------------------------------------------------------- shares

def shares(panel: pd.DataFrame, scores: pd.DataFrame, n_districts: int, high: list[int]
           ) -> pd.DataFrame:
    """Tier shares, plus `level = high_and_above` rows for the high tiers together."""
    s = scores.assign(score_version="v")
    t = by_tier(panel, s, n_districts).drop(columns=["score_version"])
    t["level"] = t.tier.map(LEVELS)
    keys = [k for k in KEYS if k in t.columns]
    hi = t[t.tier.isin(high)].groupby(keys, observed=True).agg(
        share=("share", "sum"), amount_cr=("amount_cr", "sum"),
        districts=("districts", "sum")).reindex(
        t.groupby(keys, observed=True).size().index, fill_value=0)  # none high: share 0
    hi = hi.join(t.groupby(keys, observed=True).coverage.first()).reset_index()
    hi["level"] = HIGH_LEVEL
    hi["tier"] = pd.NA
    return pd.concat([t, hi], ignore_index=True)


def _prep(panel: pd.DataFrame, basis: str, route: str) -> pd.DataFrame:
    p = panel.copy()
    p["basis"] = basis
    if "route" not in p.columns:
        p["route"] = route
    return p


def run(quarterly: pd.DataFrame, groups: pd.DataFrame | None, variants: dict,
        master: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """All variants on both panels, one long table."""
    high = cfg["high_tiers"]
    n = master.district_id.nunique()
    q = _prep(quarterly, "sanction", "all_banks")
    panels = [q]
    main_route = ROUTES["state_occupation"]
    if groups is not None:
        panels.append(_prep(groups[groups.route == main_route], "utilisation", main_route))
    rows = []

    def add(fam, var, panel, scores):
        for (b, r), g in panel.groupby(["basis", "route"]):
            t = shares(g.drop(columns=["basis", "route"]), scores, n, high)
            rows.append(t.assign(basis=b, route=r, family=fam, variant=var))

    for (fam, var), sc in variants.items():
        for p in panels:
            add(fam, var, p, sc)
    base = variants[BASELINE]
    drops = {"split_flag": set(master.district_id[master.split_flag.fillna(False)]),
             "metro_hq": set(cfg.get("metro_hq", []))}
    for d in cfg.get("sensitivity", {}).get("drop_districts", []):
        for p in panels:
            add("drop_districts", d, p[~p.district_id.isin(drops[d])], base)
    if groups is not None:
        alt = ROUTES["state_total"]
        g = _prep(groups[groups.route == alt], "utilisation", alt)
        # labelled with the main route so the range sits beside the main estimate
        add("allocation", "state_total", g.assign(route=main_route), base)
    out = pd.concat(rows, ignore_index=True)
    out["baseline"] = (out.family == BASELINE[0])
    return out


def ranges(sens: pd.DataFrame) -> pd.DataFrame:
    """Baseline share and the lowest and highest across all variants, per key and level."""
    keys = KEYS + ["level"]
    base = sens[sens.baseline].set_index(keys)[["tier", "share", "amount_cr"]]
    g = sens.groupby(keys, observed=True).share
    out = base.join(pd.DataFrame({"share_low": g.min(), "share_high": g.max(),
                                  "n_variants": g.size()}), how="left")
    out = out.rename(columns={"share": "share_credit"}).reset_index()
    out["tier"] = out.tier.fillna(0).astype(int)  # 0: the high tiers together
    return out


# ---------------------------------------------------------------------------- report

def _pct(x) -> str:
    return "" if pd.isna(x) else f"{100 * x:.0f}%"


def report(sens: pd.DataFrame, bounds: pd.DataFrame | None, out: Path) -> Path:
    hi = sens[(sens.level == HIGH_LEVEL) & (sens.sector == "all") & (sens.measure == "credit")]
    lines = ["# Exposure sensitivity (Phase 2 F)", "",
             "Generated by `python -m cri.exposure.sensitivity` from "
             "`data/processed/exposure_sensitivity.parquet`. Share of credit in the high and very "
             "high tiers, latest quarter; each variant changes one thing against the baseline "
             "(the weighted score with `configs/hazard.yaml` as it is). Variants are listed in "
             "`configs/exposure.yaml` (`sensitivity`).", ""]
    for basis, title in [("sanction", "All banks, place of sanction (quarterly panel)"),
                         ("utilisation", "Bank groups, place of utilisation (annual panel)")]:
        h = hi[hi.basis == basis]
        if h.empty:
            continue
        last = h.quarter_end.max()
        h = h[h.quarter_end == last]
        lines += [f"## {title}, {last.date()}", ""]
        if basis == "sanction":
            t = h[h.bank_group == "all"].pivot_table(index=["family", "variant"],
                                                     columns="hazard_type", values="share")
        else:
            t = h[h.hazard_type == "combined"].pivot_table(index=["family", "variant"],
                                                           columns="bank_group", values="share")
        t = t.reset_index()
        t = pd.concat([t[t.family == "baseline"], t[t.family != "baseline"]])
        cols = [c for c in t.columns if c not in ("family", "variant")]
        lines.append("| Family | Variant | " + " | ".join(cols) + " |")
        lines.append("|" + " --- |" * (len(cols) + 2))
        for _, r in t.iterrows():
            lines.append(f"| {r.family} | {r.variant} | "
                         + " | ".join(_pct(r[c]) for c in cols) + " |")
        rng = t[cols].agg(["min", "max"])
        lines.append("| **range** | all variants | "
                     + " | ".join(f"{_pct(rng.at['min', c])} to {_pct(rng.at['max', c])}"
                                  for c in cols) + " |")
        if basis == "utilisation":
            lines += ["", "Hazard type: combined. Bank groups: public, private, foreign, rrb "
                      "(regional rural banks), sfb (small finance banks)."]
        lines.append("")
    if bounds is not None and len(bounds):
        b = bounds[(bounds.score_version == "weighted") & (bounds.hazard_type == "combined")]
        last = b.quarter_end.max()
        b = b[b.quarter_end == last]
        lines += [f"## Within-state allocation bounds, {last.date()}", "",
                  "RBI gives bank-group credit per state, not per district (route 1, "
                  "`cri.exposure.bank_group`). Whatever the spread inside each state, a "
                  "group's high-tier share lies between these bounds.", "",
                  "| Bank group | State-occupation route | State-total route | Lowest | Highest |",
                  "| --- | --- | --- | --- | --- |"]
        for _, r in b.iterrows():
            lines.append(f"| {r.bank_group} | {_pct(r.share_state_occupation)} | "
                         f"{_pct(r.share_state_total)} | {_pct(r.share_low)} | "
                         f"{_pct(r.share_high)} |")
        lines.append("")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines))
    return out


# ---------------------------------------------------------------------------- build

def build(out_dir: Path | None = None, report_path: Path | None = REPORT) -> list[Path]:
    from cri.geo.districts import load_districts

    proc = config.path("processed")
    out_dir = out_dir or proc
    cfg = config.load("exposure")
    hz = config.load("hazard")
    master = pd.read_parquet(config.path("district_geometry.preferred"),
                             columns=["district_id", "state", "split_flag"])
    ids = load_districts().district_id
    variants = hazard_variants(indicators.load_inputs(proc), ids, hz, cfg.get("sensitivity", {}))
    check = pd.read_parquet(proc / "hazard_scores.parquet")
    check = check[check.score_version == "weighted"].set_index(["district_id", "hazard_type"])
    mine = variants[BASELINE].set_index(["district_id", "hazard_type"]).tier
    differ = (mine != check.tier.reindex(mine.index)).sum()
    if differ:
        log.warning("baseline tiers differ from hazard_scores.parquet in %d rows: rebuild the "
                    "hazard stage first", differ)
    quarterly = pd.read_parquet(proc / "panel_credit_deposit.parquet")
    gp = proc / BANK_GROUP_PANEL
    groups = pd.read_parquet(gp) if gp.exists() else None
    if groups is None:
        log.info("no %s: run python -m cri.exposure.bank_group for the bank groups", gp.name)
    sens = run(quarterly, groups, variants, master, cfg)
    rng = ranges(sens)
    written = []
    for name, df in [(OUT_FILE, sens), (RANGE_FILE, rng)]:
        path = out_dir / name
        df.to_parquet(path, index=False)
        written.append(path)
    if report_path is not None:
        bp = proc / "exposure_bank_group_bounds.parquet"
        written.append(report(sens, pd.read_parquet(bp) if bp.exists() else None, report_path))
    log.info("exposure sensitivity: %d variants, %d rows; written to %s", len(variants) + 3,
             len(sens), out_dir)
    return written


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for p in build():
        print(p)


if __name__ == "__main__":
    main()
