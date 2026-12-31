"""What the dashboard reads, and what it may say about it.

Tables come from data/processed (the source of truth), or from the contract samples in
tests/fixtures/contracts when CRI_DASHBOARD_SOURCE=sample (a clean checkout with no data, and
CI). Two results, the event-study effects (Phase 3) and the stress test (Phase 4), may not be
built yet. `result_status` says so, and the pages then show an empty state; they never
fall back to the contract samples for those two, because a toy number on a results page
would read as a finding. `cri.dashboard.preview` draws an explicitly labelled illustration
instead, only when the reader asks for it.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from cri import config, contracts

# --- reading -------------------------------------------------------------------------

# table name -> (file in data/processed, (contract, table) of its sample or None)
TABLES = {
    "district_master": ("district_master.parquet", ("C1", "district_master")),
    "panel": ("panel_credit_deposit.parquet", ("C2", "panel_credit_deposit")),
    "panel_sector": ("panel_credit_sector.parquet", None),
    "hazard_scores": ("hazard_scores.parquet", ("C3", "hazard_scores")),
    "hazard_indicators": ("hazard_indicators.parquet", ("C3", "hazard_indicators")),
    "events": ("events.parquet", ("C4", "events")),
    "event_district": ("event_district.parquet", ("C4", "event_district")),
    "scenarios": ("scenarios.parquet", ("C4", "scenarios")),
    "scenario_district": ("scenario_district.parquet", ("C4", "scenario_district")),
    "disaster_records": ("disaster_records.parquet", None),
    "exposure_by_sector": ("exposure_by_sector.parquet", None),
    "exposure_trend": ("exposure_trend.parquet", None),
    # Phase 2 E/F (cri.exposure.sensitivity, cri.exposure.bank_group), when built
    "exposure": ("exposure.parquet", None),
    "exposure_bank_group_bounds": ("exposure_bank_group_bounds.parquet", None),
    "model_runs": ("model_runs.parquet", None),
    "effects": ("effects.parquet", None),  # never sampled: see the module docstring
    "effects_path": ("effects_path.parquet", None),  # C5 0.2: one row per event quarter
    "stress_results": ("stress_results.parquet", None),
}
RESULTS = ("effects", "effects_path", "stress_results")


def source_kind() -> str:
    kind = os.environ.get("CRI_DASHBOARD_SOURCE", os.environ.get("CRI_API_SOURCE", "parquet"))
    if kind not in ("parquet", "sample"):
        raise ValueError(f"CRI_DASHBOARD_SOURCE must be parquet or sample, not {kind!r}")
    return kind


def processed_dir() -> Path:
    return config.path("processed")


def read(name: str, kind: str | None = None) -> pd.DataFrame | None:
    """The table, or None when it is not built (or has no sample in sample mode)."""
    file, sample = TABLES[name]
    if (kind or source_kind()) == "sample":
        if sample is None:
            return None
        spec = contracts.get_table(*sample)
        df = contracts.read_table(contracts.REPO_ROOT / spec.sample, spec)
    else:
        path = processed_dir() / file
        if not path.exists():
            return None
        df = pd.read_parquet(path)
    if "geometry" in df.columns:  # the maps use the simplified layer instead
        df = df.drop(columns="geometry")
    return df


def result_status(df: pd.DataFrame | None) -> str:
    """'published' when the result table exists and has rows, else 'pending'."""
    return "published" if df is not None and len(df) else "pending"


# --- provenance for the footer and the method page ----------------------------------------

@dataclass(frozen=True)
class Provenance:
    data_version: str  # the version tag the tables carry
    panel_to: str | None  # last quarter in the panel, e.g. "Mar 2026"
    last_update: str | None  # last successful pipeline step, from run_log.csv
    source: str  # parquet or sample


def data_versions(tables: dict[str, pd.DataFrame | None]) -> pd.DataFrame:
    """One row per table: rows, data version(s) and whether it is built."""
    rows = []
    for name, df in tables.items():
        if df is None:
            rows.append({"table": name, "built": False, "rows": 0, "data_version": None})
            continue
        dv = sorted(df["data_version"].dropna().astype(str).unique()) \
            if "data_version" in df.columns else []
        rows.append({"table": name, "built": True, "rows": len(df),
                     "data_version": ", ".join(dv) or None})
    return pd.DataFrame(rows)


def last_update(run_log: Path | None = None, processed: Path | None = None) -> str | None:
    """When the tables last changed: the later of the last step in the run log that did not
    fail and the newest table in data/processed (not every stage writes to the run log)."""
    times = []
    path = run_log or config.path("runs")
    if path.exists():
        with path.open(newline="") as f:
            times += [datetime.fromisoformat(r["started_at"]) for r in csv.DictReader(f)
                      if r.get("status") != "failed"]
    folder = processed or processed_dir()
    if folder.exists():
        times += [datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                  for p in folder.glob("*.parquet")]
    return max(times).strftime("%d %b %Y") if times else None


def provenance(panel: pd.DataFrame | None, kind: str | None = None) -> Provenance:
    kind = kind or source_kind()
    dv = config.load("project").get("data_version", "dev")
    to = None
    if panel is not None and len(panel):
        if "data_version" in panel.columns:
            dv = str(panel["data_version"].dropna().iloc[0])
        to = pd.Timestamp(panel["quarter_end"].max()).strftime("%b %Y")
    return Provenance(dv, to, last_update() if kind == "parquet" else None, kind)


# --- exposure -----------------------------------------------------------------------------

def exposure_cfg() -> dict:
    return config.load("exposure")


def tier_shares(panel: pd.DataFrame, scores: pd.DataFrame,
                exclude: list[int] | tuple[int, ...] = ()) -> pd.DataFrame:
    """Share of the all-India amount in each hazard tier, per quarter, measure, score version
    and hazard: the Phase 2 D table, here recomputed so a reader can leave districts out."""
    from cri.exposure.district_exposure import by_tier

    n = scores.district_id.nunique()
    p = panel[(panel.bank_group == "all") & (panel.sector == "all")]
    if exclude:
        p = p[~p.district_id.isin(exclude)]
        scores = scores[~scores.district_id.isin(exclude)]
        n -= len(set(exclude))
    if "series_break" not in p.columns:
        p = p.assign(series_break=False)
    out = by_tier(p, scores, n)
    out["quarter_end"] = pd.to_datetime(out["quarter_end"])
    return out


def high_share(tiers: pd.DataFrame, high: list[int] | None = None) -> pd.DataFrame:
    """Share in the high tiers per quarter, measure, version and hazard."""
    high = high or exposure_cfg()["high_tiers"]
    t = tiers[tiers.tier.isin(high)]
    return t.groupby(["quarter_end", "measure", "score_version", "hazard_type"],
                     as_index=False).share.sum()


COMPOSITE_VERSIONS = ("weighted", "rank_avg", "pca")


def version_range(hs: pd.DataFrame, versions=COMPOSITE_VERSIONS) -> pd.DataFrame:
    """Low and high of the high-tier share across the composite score versions: the
    sensitivity range shown beside every exposure figure."""
    h = hs[hs.score_version.isin(versions)]
    return h.groupby(["quarter_end", "measure", "hazard_type"], as_index=False) \
        .share.agg(low="min", high="max")


def _all_banks(expo: pd.DataFrame, measure: str, hazard: str) -> pd.DataFrame:
    return expo[(expo.bank_group == "all") & (expo.sector == "all")
                & (expo.measure == measure) & (expo.hazard_type == hazard)]


def sensitivity_tiers(expo: pd.DataFrame | None, measure: str, hazard: str, quarter
                      ) -> pd.DataFrame | None:
    """Per tier 1-4 in one quarter: the baseline share and its range across the Phase 2 F
    variants (all banks, place of sanction): tier, low, high."""
    if expo is None or expo.empty:
        return None
    e = _all_banks(expo, measure, hazard)
    e = e[(e.tier > 0) & (pd.to_datetime(e.quarter_end) == pd.Timestamp(quarter))]
    if "basis" in e.columns:
        e = e[e.basis == "sanction"]
    if e.empty:
        return None
    return e.rename(columns={"share_low": "low", "share_high": "high"})[["tier", "low", "high"]]


def sensitivity_range(expo: pd.DataFrame | None, measure: str, hazard: str
                      ) -> pd.DataFrame | None:
    """Baseline high-tier share and its range across the Phase 2 F variants (all banks,
    place of sanction), per quarter: quarter_end, share, low, high, n_variants."""
    if expo is None or expo.empty:
        return None
    e = _all_banks(expo, measure, hazard)
    e = e[e.tier == 0]
    if "basis" in e.columns:
        e = e[e.basis == "sanction"]
    if "route" in e.columns:
        e = e[e.route == "all_banks"]
    if e.empty:
        return None
    out = e.rename(columns={"share_credit": "share", "share_low": "low", "share_high": "high"})
    out["quarter_end"] = pd.to_datetime(out["quarter_end"])
    cols = [c for c in ["quarter_end", "share", "low", "high", "n_variants"] if c in out.columns]
    return out[cols].sort_values("quarter_end")


def bank_group_bounds(bounds: pd.DataFrame | None, hazard: str, version: str, quarter
                      ) -> pd.DataFrame | None:
    """Each bank group's high-tier share in the latest March on or before `quarter`, with
    the bounds that hold whatever the spread of its lending inside each state."""
    if bounds is None or bounds.empty:
        return None
    b = bounds[(bounds.hazard_type == hazard) & (bounds.score_version == version)].copy()
    b["quarter_end"] = pd.to_datetime(b["quarter_end"])
    b = b[b.quarter_end <= pd.Timestamp(quarter)]
    if b.empty:
        return None
    b = b[b.quarter_end == b.quarter_end.max()]
    est = "share_state_occupation" if "share_state_occupation" in b.columns else "share"
    return b.rename(columns={est: "share", "share_low": "low", "share_high": "high"})[
        ["quarter_end", "bank_group", "share", "low", "high"]]


def district_view(panel: pd.DataFrame, scores: pd.DataFrame, master: pd.DataFrame,
                  quarter, measure: str, version: str) -> pd.DataFrame:
    """One row per district for a quarter: amount, share of India, and its three tiers."""
    p = panel[(pd.to_datetime(panel.quarter_end) == pd.Timestamp(quarter))
              & (panel.measure == measure) & (panel.bank_group == "all")
              & (panel.sector == "all")][["district_id", "amount_cr"]]
    s = scores[scores.score_version == version].pivot_table(
        index="district_id", columns="hazard_type", values="tier")
    s = s.reindex(columns=["flood", "cyclone", "combined"])
    s.columns = [f"{c}_tier" for c in s.columns]
    d = master[["district_id", "name", "state", "population"]].merge(p, how="left") \
        .merge(s, left_on="district_id", right_index=True, how="left")
    d["share"] = d.amount_cr / d.amount_cr.sum()
    return d


def sector_high_share(sector_tiers: pd.DataFrame, high: list[int] | None = None) -> pd.DataFrame:
    """Share of each sector's credit in the high tiers (annual, by place of utilisation)."""
    high = high or exposure_cfg()["high_tiers"]
    t = sector_tiers[(sector_tiers.bank_group == "all") & sector_tiers.tier.isin(high)]
    out = t.groupby(["quarter_end", "sector", "score_version", "hazard_type"],
                    as_index=False).share.sum()
    out["quarter_end"] = pd.to_datetime(out["quarter_end"])
    return out


def series_breaks() -> list[pd.Timestamp]:
    """Quarters where the RBI series changes (configs/panel.yaml), drawn on every trend."""
    cfg = config.load("panel")
    out = []
    for b in cfg.get("series_breaks", []) or []:
        when = b.get("quarter_end") if isinstance(b, dict) else b
        if when:
            out.append(pd.Timestamp(when))
    return out


# --- events --------------------------------------------------------------------------------

def event_districts(event_id: str, event_district: pd.DataFrame,
                    master: pd.DataFrame) -> pd.DataFrame:
    """Every district with its role in the event: heavily treated, treated, excluded (the
    buffer kept out of the control pool) or candidate control."""
    e = event_district[event_district.event_id == event_id]
    d = master[["district_id", "name", "state"]].merge(e, on="district_id", how="left")
    role = pd.Series("Candidate control", index=d.index, dtype=object)
    flag = {c: d[c].astype("boolean").fillna(False).to_numpy(dtype=bool)
            for c in ["excluded", "treated", "heavily_treated"]}
    role[flag["excluded"]] = "Excluded buffer"
    role[flag["treated"]] = "Treated"
    role[flag["heavily_treated"]] = "Heavily treated"
    d["role"] = role
    return d


def district_events(district_id: int, event_district: pd.DataFrame,
                    events: pd.DataFrame) -> pd.DataFrame:
    """Catalogue events that touched one district, with its role in each."""
    e = event_district[(event_district.district_id == district_id)
                       & (event_district.treated | event_district.excluded)]
    e = e.merge(events[["event_id", "name", "hazard_type", "impact_quarter"]], on="event_id")
    e["role"] = e.apply(lambda r: "heavily treated" if r.heavily_treated else
                        "treated" if r.treated else "buffer (excluded)", axis=1)
    return e.sort_values("impact_quarter")
