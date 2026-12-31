"""Phase 2 E, route 1: lending exposure of each bank group.

RBI publishes credit by district for all banks together, and credit by bank group only per
state (Table 5.6 / 3.6, cri.ingest.rbi_bank_group). Both are annual (March), by place of
utilisation, with the same occupations, and their state totals agree exactly (checked for
every state and year, 2017 to 2026). So each bank group's credit in a state is known; how it
is spread over the state's districts is not. This module estimates it two ways and bounds it:

- `state_occupation` (the main estimate): within a state and occupation, each bank group
  holds the same share of every district's credit, its share of the state's credit for that
  occupation. A district rich in farm credit gets more RRB and public-bank credit than one rich
  in personal loans. Where a district's occupations do not add up to its total, its total is
  split with the state's all-occupation shares instead.
- `state_total`: the same with the state's all-occupation shares only, ignoring occupation.
- `bounds`: no assumption at all inside a state. A bank group's credit in a state's high-tier
  districts can be anything from max(0, its state credit minus the state's credit outside
  them) to min(its state credit, the state's credit inside them). Summed over states this
  gives the widest range the published tables allow.

The occupation rows also give the sector split by bank group (agriculture, industry,
services, personal, other), which no RBI table has at district level.

What the route assumes and how wrong it can be (the uncertainty note the task list asks for):
inside a state, the estimates spread each bank group like all banks of the same occupation.
That fails where one group is concentrated in a few districts: RRBs are regional and many
cover only part of a state, and foreign and private banks lend mostly in cities. The bounds
show how far the truth can lie from the estimate; where they are narrow the state mix
decides the answer, where they are wide the within-state assumption does.

Outputs (data/processed):

- `panel_credit_bank_group.parquet`: the C2 panel's columns, credit per Census 2011 district,
  March, bank group (public, private, foreign, rrb, sfb, all) and sector, with `basis =
  utilisation` and the allocation method in `route` (`group_state_occupation`,
  `group_state_total`).
- `exposure_bank_group.parquet`: the tier table of cri.exposure.district_exposure for that
  panel, with `route`.
- `exposure_bank_group_bounds.parquet`: per March, bank group, score version and hazard type,
  the high-tier share from both routes and its lower and upper bound.

    python -m cri.exposure.bank_group
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from cri import config
from cri.exposure.district_exposure import by_tier
from cri.exposure.panel import apply_crosswalk, data_version
from cri.ingest import rbi_bank_group
from cri.ingest.rbi_annual import SECTORS
from cri.ingest.rbi_annual import interim_path as occupation_path

log = logging.getLogger(__name__)

PANEL_FILE = "panel_credit_bank_group.parquet"
TIER_FILE = "exposure_bank_group.parquet"
BOUNDS_FILE = "exposure_bank_group_bounds.parquet"
ROUTES = {"state_occupation": "group_state_occupation", "state_total": "group_state_total"}
GROUPS = rbi_bank_group.BANK_GROUPS + ["all"]
SECTOR_ORDER = ["agriculture", "industry", "services", "personal", "other", "all"]
COLUMNS = ["district_id", "quarter_end", "bank_group", "measure", "sector", "basis", "route",
           "amount_cr", "series_break", "split_flag", "imputed_share", "data_version"]
LABEL = ["quarter_end", "rbi_state", "rbi_district"]


def group_shares(sbg: pd.DataFrame) -> pd.DataFrame:
    """Each bank group's share of all banks per (March, state, occupation); `total` is the
    all-occupation row. Rows where all banks have no credit are left out."""
    w = sbg.pivot_table(index=["quarter_end", "rbi_state", "occupation"], columns="bank_group",
                        values="amount_cr", aggfunc="sum", fill_value=0.0)
    w = w[w["all"] > 0]
    groups = [g for g in rbi_bank_group.BANK_GROUPS if g in w.columns]
    sh = w[groups].div(w[groups].sum(axis=1), axis=0)  # shares add to exactly 1
    sh = sh.stack().rename("share").reset_index()
    # a group with no column that year (small finance banks in March 2017) gets no rows
    present = sbg[sbg.bank_group != "all"][["quarter_end", "bank_group"]].drop_duplicates()
    return sh.merge(present, on=["quarter_end", "bank_group"])


def usable_split(occ: pd.DataFrame, tolerance: float = 0.01) -> pd.Series:
    """Per label: True where its occupations add up to its total (within `tolerance`)."""
    tot = occ[occ.occupation == "total"].set_index(LABEL).amount_cr
    parts = occ[occ.occupation != "total"].groupby(LABEL).amount_cr.sum(min_count=1)
    j = pd.concat([tot.rename("total"), parts.rename("parts")], axis=1)
    ok = (j.parts - j.total).abs() <= tolerance * j.total.abs() + 0.01
    return ok.fillna(False).rename("usable")


def allocate(occ: pd.DataFrame, shares: pd.DataFrame, route: str) -> pd.DataFrame:
    """RBI label rows (occupations and total) to rows per label, bank group and sector."""
    occ = occ[occ.amount_cr.notna()]
    total = occ[occ.occupation == "total"]
    by_total = total.merge(shares[shares.occupation == "total"].drop(columns="occupation"),
                           on=["quarter_end", "rbi_state"])
    by_total["amount_cr"] = by_total.amount_cr * by_total.share
    if route == "state_total":
        out = by_total.assign(sector="all")
    elif route == "state_occupation":
        ok = usable_split(occ)
        lab = occ.join(ok, on=LABEL)
        split = lab[lab.usable.fillna(False) & (lab.occupation != "total")]
        rows = split.merge(shares, on=["quarter_end", "rbi_state", "occupation"])
        rows["amount_cr"] = rows.amount_cr * rows.share
        rows["sector"] = rows.occupation.map(SECTORS)
        whole = rows.assign(sector="all")
        fallback = by_total.join(ok, on=LABEL)
        fallback = fallback[~fallback.usable.fillna(False)].assign(sector="all")
        out = pd.concat([rows, whole, fallback], ignore_index=True)
    else:
        raise ValueError(f"unknown route {route!r}")
    out = out.groupby(LABEL + ["bank_group", "sector"], as_index=False).amount_cr.sum()
    allb = out.groupby(LABEL + ["sector"], as_index=False).amount_cr.sum() \
        .assign(bank_group="all")
    return pd.concat([out, allb], ignore_index=True)


def build_panel(occ: pd.DataFrame, sbg: pd.DataFrame, xw: pd.DataFrame,
                master: pd.DataFrame) -> pd.DataFrame:
    occ = occ[occ.quarter_end.isin(set(sbg.quarter_end))]
    missing = set(occ.rbi_state) - set(sbg.rbi_state)
    if missing:
        raise ValueError(f"states in the district table but not the bank-group table: "
                         f"{sorted(missing)}")
    shares = group_shares(sbg)
    parts = []
    for route, name in ROUTES.items():
        long = allocate(occ, shares, route).assign(measure="credit", n_offices=np.nan)
        agg = apply_crosswalk(long, xw).drop(columns="n_offices")
        parts.append(agg.assign(route=name))
    p = pd.concat(parts, ignore_index=True)
    p["basis"] = "utilisation"
    p["series_break"] = p.quarter_end.dt.year == 2017  # no small finance bank column yet
    p = p.merge(master[["district_id", "split_flag"]], on="district_id", how="left")
    p["data_version"] = data_version()
    p["district_id"] = p.district_id.astype(int)
    p["bank_group"] = pd.Categorical(p.bank_group, GROUPS)
    p["sector"] = pd.Categorical(p.sector, SECTOR_ORDER)
    p = p.sort_values(["route", "district_id", "quarter_end", "bank_group", "sector"])
    p["bank_group"] = p.bank_group.astype(str)
    p["sector"] = p.sector.astype(str)
    return p[COLUMNS].reset_index(drop=True)


def tier_table(panel: pd.DataFrame, scores: pd.DataFrame, n_districts: int) -> pd.DataFrame:
    parts = [by_tier(g, scores, n_districts).assign(route=r)
             for r, g in panel.groupby("route")]
    return pd.concat(parts, ignore_index=True)


def bounds(panel: pd.DataFrame, scores: pd.DataFrame, master: pd.DataFrame,
           high: list[int]) -> pd.DataFrame:
    """High-tier share of each bank group: both routes, and the bounds that hold whatever the
    spread inside each state (see the module docstring)."""
    p = panel[(panel.sector == "all") & panel.amount_cr.notna()]
    p = p.merge(master[["district_id", "state"]], on="district_id")
    rows = []
    for (sv, hz), s in scores.groupby(["score_version", "hazard_type"]):
        hi = set(s.district_id[s.tier.isin(high)])
        m = p.assign(high=p.district_id.isin(hi))
        m["hi_amt"] = m.amount_cr.where(m.high, 0.0)
        st = m.groupby(["route", "quarter_end", "bank_group", "state"])[
            ["amount_cr", "hi_amt"]].sum().reset_index()
        est = st.groupby(["route", "quarter_end", "bank_group"])[["amount_cr", "hi_amt"]].sum()
        est = (est.hi_amt / est.amount_cr).unstack("route")
        est.columns = [f"share_{c.removeprefix('group_')}" for c in est.columns]
        # bounds from the main route's state totals (both routes give the same ones)
        main = st[st.route == ROUTES["state_occupation"]]
        allb = main[main.bank_group == "all"].set_index(["quarter_end", "state"])
        g = main[main.bank_group != "all"].join(
            allb[["amount_cr", "hi_amt"]].rename(columns={"amount_cr": "T", "hi_amt": "H"}),
            on=["quarter_end", "state"])
        g["lo"] = np.maximum(0.0, g.amount_cr - (g["T"] - g["H"]))
        g["up"] = np.minimum(g.amount_cr, g["H"])
        b = g.groupby(["quarter_end", "bank_group"])[["amount_cr", "lo", "up"]].sum()
        b = pd.DataFrame({"share_low": b.lo / b.amount_cr, "share_high": b.up / b.amount_cr})
        out = est.join(b).reset_index()
        out["share_low"] = out.share_low.fillna(out.share_state_occupation)
        out["share_high"] = out.share_high.fillna(out.share_state_occupation)
        rows.append(out.assign(score_version=sv, hazard_type=hz))
    return pd.concat(rows, ignore_index=True)


def build(out_dir: Path | None = None) -> list[Path]:
    proc = config.path("processed")
    out_dir = out_dir or proc
    occ = pd.read_parquet(occupation_path())
    sbg = pd.read_parquet(rbi_bank_group.interim_path())
    xw = pd.read_parquet(proc / "crosswalk_annual_to_c2011.parquet")
    master = pd.read_parquet(config.path("district_geometry.preferred"),
                             columns=["district_id", "state", "split_flag"])
    scores = pd.read_parquet(proc / "hazard_scores.parquet")
    high = config.load("exposure")["high_tiers"]
    panel = build_panel(occ, sbg, xw, master)
    tables = {PANEL_FILE: panel,
              TIER_FILE: tier_table(panel, scores, master.district_id.nunique()),
              BOUNDS_FILE: bounds(panel, scores, master, high)}
    written = []
    for name, df in tables.items():
        path = out_dir / name
        df.to_parquet(path, index=False)
        written.append(path)
    log.info("bank-group exposure: %d panel rows, %d years; written to %s", len(panel),
             panel.quarter_end.nunique(), out_dir)
    return written


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for p in build():
        print(p)


if __name__ == "__main__":
    main()
