"""Exposure: how much credit and deposits sit in each hazard tier, and where."""

import pandas as pd
import streamlit as st

from cri.dashboard import data, figures, ui
from cri.dashboard import style as S

ui.header("Exposure", "How much bank lending sits in hazardous districts",
          "Shares of the all-India total booked in each hazard tier. The range beside each "
          "figure shows how far it moves when the method changes (score version, weights, "
          "tier cut-offs, footprint rules), so a result that depends on the method shows it.")
ui.caveat()

panel, scores, master = ui.table("panel"), ui.table("hazard_scores"), ui.table("district_master")
if panel is None or scores is None or master is None:
    ui.pending("Exposure tables are not built on this checkout",
               "Run <code>make exposure</code>, or <code>make dashboard-sample</code> for the "
               "toy data.")
    st.stop()

cfg = data.exposure_cfg()
high = cfg["high_tiers"]
bounds_t = ui.table("exposure_bank_group_bounds")
have = set(panel.bank_group) | (set(bounds_t.bank_group) if bounds_t is not None else set())
groups = [g for g in S.BANK_GROUPS if g in have]
quarters = sorted(pd.to_datetime(panel.quarter_end).unique())

with st.container(horizontal=True, gap="medium", vertical_alignment="bottom"):
    group = st.selectbox("Bank group", groups, format_func=S.BANK_GROUPS.get,
                         disabled=len(groups) == 1, width=260,
                         help="RBI's district tables give all banks together. Bank-group "
                              "shares come from the annual state-by-bank-group table (Phase 2 "
                              "E), always with the bounds that hold whatever the spread of a "
                              "group's lending inside each state.")
    measure = st.segmented_control("Measure", list(S.MEASURES), default="credit",
                                   format_func=S.MEASURES.get, required=True, key="ex_measure")
    hazard = st.segmented_control("Hazard", list(S.HAZARD_NAMES), default="combined",
                                  format_func=S.HAZARD_NAMES.get, required=True, key="ex_hazard")
    versions = [v for v in S.SCORE_VERSIONS
                if not scores[(scores.score_version == v) & (scores.hazard_type == hazard)].empty]
    if st.session_state.get("ex_version") not in versions:
        st.session_state["ex_version"] = cfg["report_version"] \
            if cfg["report_version"] in versions else versions[0]
    version = st.segmented_control("Score version", versions, format_func=S.SCORE_VERSIONS.get,
                                   required=True, key="ex_version")

with st.container(horizontal=True, gap="large", vertical_alignment="center"):
    quarter = st.select_slider("Quarter", quarters, value=quarters[-1],
                               format_func=lambda q: pd.Timestamp(q).strftime("%b %Y"),
                               key="ex_quarter", width=520)
    no_metro = st.toggle("Leave out the six metro credit centres", key="ex_no_metro",
                         help="Mumbai, Delhi, Chennai, Bangalore Urban, Kolkata and Hyderabad. "
                              "Credit is booked where it is sanctioned, so head-office lending "
                              "sits there (docs/00_location_basis.md).")

tiers = ui.tier_shares(no_metro)
q = pd.Timestamp(quarter)
cur = tiers[(tiers.quarter_end == q) & (tiers.measure == measure) & (tiers.hazard_type == hazard)]
hs = data.high_share(tiers, high)
hs_m = hs[(hs.measure == measure) & (hs.hazard_type == hazard)]
rng = data.version_range(hs_m)
now = hs_m[(hs_m.quarter_end == q) & (hs_m.score_version == version)].share
now_r = rng[rng.quarter_end == q]
share = float(now.iloc[0]) if len(now) else float("nan")
lo, hi_ = (float(now_r.low.iloc[0]), float(now_r.high.iloc[0])) if len(now_r) else (share, share)
range_note = "across score versions"
# Phase 2 F: the range across every sensitivity variant, around the weighted baseline
sens = None if no_metro else data.sensitivity_range(ui.table("exposure"), measure, hazard)
use_sens = sens is not None and version == "weighted"
if use_sens:
    sq = sens[sens.quarter_end == q]
    if len(sq):
        lo, hi_ = float(sq.low.iloc[0]), float(sq.high.iloc[0])
        nv = int(sq.n_variants.iloc[0]) if "n_variants" in sq.columns else None
        range_note = f"across {nv} sensitivity variants" if nv else "across sensitivity variants"
bg = data.bank_group_bounds(bounds_t, hazard, version, q)

ex = set(cfg["metro_hq"]) if no_metro else set()
sv = scores[(scores.score_version == version) & (scores.hazard_type == hazard)
            & ~scores.district_id.isin(ex)]
in_high = sv[sv.tier.isin(high)].district_id
m = master[~master.district_id.isin(ex)]
pop_share = m[m.district_id.isin(in_high)].population.sum() / m.population.sum()
amount = cur[(cur.score_version == version) & cur.tier.isin(high)].amount_cr.sum()
mname = S.MEASURES[measure].lower()

first = ui.stat(f"{S.MEASURES[measure]} in high-hazard districts", S.pct(share),
                f"Range <b>{S.pct_range(lo, hi_)}</b> {range_note}")
if group != "all" and bg is not None and (bg.bank_group == group).any() and measure == "credit":
    g = bg[bg.bank_group == group].iloc[0]
    first = ui.stat(f"{S.BANK_GROUPS[group]}: credit in high-hazard districts",
                    S.pct(g.share), f"Bounds <b>{S.pct_range(g.low, g.high)}</b>, March "
                    f"{g.quarter_end:%Y}, place of utilisation")
elif group != "all":
    st.info("Bank-group shares exist for credit only, in March of each year. The figures "
            "below are for all banks.", icon=":material/info:")
ui.stats([
    first,
    ui.stat("Districts in the high tiers", S.pct(len(in_high) / max(len(sv), 1)),
            f"{len(in_high)} of {len(sv)} districts"),
    ui.stat("Population in the high tiers", S.pct(pop_share), "Census 2011"),
    ui.stat(f"Amount in the high tiers, {q:%b %Y}", S.crore(amount),
            f"{mname.capitalize()} outstanding, nominal"),
])
if version == "susceptibility":
    st.caption("The susceptibility model is a different kind of score (a predicted probability "
               "of flooding), so it is not part of the range across composite versions.")

st.space("small")
a, b = st.columns([2, 3], gap="large")
with a:
    st.markdown(f"##### Share of {mname} by {S.HAZARD_NAMES[hazard].lower()} tier")
    by_t = cur[cur.score_version == version][["tier", "share"]]
    comp = cur[cur.score_version.isin(data.COMPOSITE_VERSIONS)]
    r = comp.groupby("tier", as_index=False).share.agg(low="min", high="max")
    whisker = "the composite score versions"
    st_r = data.sensitivity_tiers(ui.table("exposure"), measure, hazard, q) \
        if use_sens else None
    if st_r is not None:
        r, whisker = st_r, "the sensitivity variants"
    if by_t.empty:
        st.caption("No figures for this quarter.")
    else:
        ui.plot(figures.tier_bars(by_t, r), key="ex_tiers")
        st.caption(f"Whiskers: lowest and highest share across {whisker}.")
with b:
    st.markdown(f"##### Share in the high tiers since {pd.Timestamp(quarters[0]):%Y}")
    series = hs_m[hs_m.score_version == version]
    band, band_name = (rng, "Score-version range") \
        if version in data.COMPOSITE_VERSIONS else (None, "")
    if use_sens:
        band, band_name = sens, "Sensitivity range"
    ui.plot(figures.trend(series, band, data.series_breaks(), S.HAZARD_COLORS[hazard],
                          f"{S.SCORE_VERSIONS[version]} score", band_name=band_name),
            key="ex_trend")
    st.caption("Dotted lines mark changes in RBI's reporting (configs/panel.yaml). After March "
               "2023 only March figures exist.")

st.space("small")
c, d = st.columns([2, 3], gap="large")
with c:
    st.markdown("##### By sector")
    sec = ui.table("exposure_by_sector")
    if sec is None or no_metro:
        st.caption("The sector split comes from RBI's annual tables, where credit is counted "
                   "where it is used. " + ("It is not computed without the metros."
                                           if no_metro else "Not built on this checkout."))
    else:
        sh = data.sector_high_share(sec, high)
        sh = sh[(sh.hazard_type == hazard) & (sh.quarter_end <= q)]
        if sh.empty:
            st.caption("No annual sector table on or before this quarter.")
        else:
            yr = sh.quarter_end.max()
            sh = sh[sh.quarter_end == yr]
            rr = sh[sh.score_version.isin(data.COMPOSITE_VERSIONS)].groupby(
                "sector", as_index=False).share.agg(low="min", high="max")
            dd = sh[sh.score_version == version][["sector", "share"]].merge(rr, on="sector")
            dd["label"] = dd.sector.map(S.SECTORS)
            ui.plot(figures.range_dots(dd, "label", S.HAZARD_COLORS[hazard]), key="ex_sector")
            st.caption(f"Share of each sector's credit in the high tiers, March {yr:%Y} "
                       "(annual tables, place of utilisation).")
with d:
    st.markdown("##### By bank group")
    if bg is None:
        st.caption("Bank-group shares (Phase 2 E) are not built on this checkout. RBI's "
                   "district tables give all banks together, so each group's share is "
                   "estimated from the annual state-by-bank-group table.")
    else:
        bb = bg.assign(label=bg.bank_group.map(
            lambda x: "All banks (by use)" if x == "all" else S.BANK_GROUPS.get(x, x)))
        ui.plot(figures.range_dots(bb, "label", S.HAZARD_COLORS[hazard], height=280,
                                   range_name="Bounds"), key="ex_groups")
        st.caption(f"Share of each group's credit in the high tiers, March "
                   f"{bg.quarter_end.iloc[0]:%Y}. The bar is the range that holds whatever "
                   "the spread of a group's lending inside each state; it is wide for "
                   "regional rural, small finance and foreign banks.")

st.space("small")
st.markdown(f"##### Districts carrying the most {mname} in the high tiers")
dv = data.district_view(panel, scores, master, q, measure, version)
dv = dv[~dv.district_id.isin(ex)]
dv["share"] = dv.amount_cr / dv.amount_cr.sum()
col = f"{hazard}_tier"
top = dv[dv[col].isin(high)].nlargest(12, "amount_cr")
if top.empty:
    st.caption("No district in the high tiers has a figure this quarter.")
else:
    view = pd.DataFrame({
        "District": top.name, "State": top.state,
        "Flood": top.flood_tier.map(S.tier_label),
        "Cyclone": top.cyclone_tier.map(S.tier_label),
        f"Share of India's {mname}": top.share,
        "Amount (₹ crore)": top.amount_cr.round(0)})
    st.dataframe(view, hide_index=True, width="stretch", column_config={
        f"Share of India's {mname}": st.column_config.ProgressColumn(
            format="percent", min_value=0, max_value=float(top.share.max())),
        "Amount (₹ crore)": st.column_config.NumberColumn(format="localized")})

with st.expander("About the range, and what is still to come"):
    st.markdown(
        "- The range is the lowest and highest result across the three composite score "
        "versions (weighted, rank average, PCA). It is a method sensitivity, not a sampling "
        "interval: the shares are totals, not estimates.\n"
        "- With the weighted score, once Phase 2 F is built, the range is instead the lowest "
        "and highest across all its sensitivity variants (score version, weights, tier "
        "cut-offs, cyclone radius, flood threshold, dropped districts).\n"
        "- Amounts are nominal rupees crore of outstanding credit or deposits, by the district "
        "where the account is booked.")
