"""Overview: the three results, what each one says so far, and where to look next."""

import streamlit as st

from cri.dashboard import data, ui
from cri.dashboard import style as S

ui.header("Climate risk in Indian bank lending",
          "Where bank lending meets flood and cyclone risk",
          "District hazard scores, the share of credit and deposits sitting in hazardous "
          "districts, what past disasters did to lending, and a stress test built from those "
          "measured effects. Every number comes with its interval.")
ui.caveat()

tiers = ui.tier_shares()
effects, stress = ui.table("effects"), ui.table("stress_results")
high = ui.high_tiers()

st.space("small")
c1, c2, c3 = st.columns(3, gap="medium")

with c1, st.container(border=True, height="stretch"):
    st.html(ui.chip("Available", "ok") + ' <span class="cri-legend">Phase 2</span>')
    st.markdown("#### 1. Exposure")
    if tiers is not None:
        hs = data.high_share(tiers, high)
        q = hs.quarter_end.max()
        now = hs[(hs.quarter_end == q) & (hs.measure == "credit")
                 & (hs.hazard_type == "combined")]
        rng = data.version_range(now)
        lo, hi, how = rng.low.iloc[0], rng.high.iloc[0], "across score versions"
        sens = data.sensitivity_range(ui.table("exposure"), "credit", "combined")
        if sens is not None and (sens.quarter_end == q).any():
            r = sens[sens.quarter_end == q].iloc[0]
            lo, hi, how = r.low, r.high, "across the sensitivity variants"
        main = now[now.score_version == data.exposure_cfg()["report_version"]].share
        st.html(ui.stat(f"Credit in high-hazard districts, {q:%b %Y}",
                        S.pct(main.iloc[0]) if len(main) else "n/a",
                        f"Range <b>{S.pct_range(lo, hi)}</b> {how}. High or very high flood "
                        "or cyclone tier."))
    else:
        st.caption("The panel or the hazard scores are not built on this checkout.")
    st.page_link("views/exposure.py", label="Explore exposure", icon=":material/arrow_forward:")

with c2, st.container(border=True, height="stretch"):
    ok = data.result_status(effects) == "published"
    st.html(ui.chip("Available" if ok else "In progress", "ok" if ok else "wait")
            + ' <span class="cri-legend">Phase 3</span>')
    st.markdown("#### 2. Effects of past events")
    if ok:
        prim = effects[effects.primary.astype(bool)]
        st.caption(f"{effects.event_id.nunique()} events, {len(prim)} pre-registered "
                   "headline estimates, each with its interval.")
    else:
        st.caption("The event study is being run. Until its tables are built this page shows "
                   "the footprints, the treated districts and the control pool, but no "
                   "estimates.")
    st.page_link("views/events.py", label="Open the event explorer",
                 icon=":material/arrow_forward:")

with c3, st.container(border=True, height="stretch"):
    ok = data.result_status(stress) == "published"
    st.html(ui.chip("Available" if ok else "In progress", "ok" if ok else "wait")
            + ' <span class="cri-legend">Phase 4</span>')
    st.markdown("#### 3. Stress test")
    sc = ui.table("scenarios")
    n = 0 if sc is None else len(sc)
    if ok:
        st.caption(f"{stress.scenario_id.nunique()} scenarios with medians and intervals by "
                   "bank group.")
    else:
        st.caption(f"{n} scenario footprints are defined (replays, shifted, scaled and "
                   "compound). Results follow the event study, because they are built from "
                   "its measured effects.")
    st.page_link("views/stress.py", label="See the scenarios", icon=":material/arrow_forward:")

st.space("medium")
left, right = st.columns([3, 2], gap="large")
with left:
    st.markdown("##### How to read this dashboard")
    st.markdown(
        "- **Hazard map.** Each district's flood, cyclone and combined hazard tier, under each "
        "score version. Click a district for its indicators and the events that hit it.\n"
        "- **Exposure.** How much credit and deposits sit in each tier, the trend since 2004, "
        "the split by sector and the districts that carry it.\n"
        "- **Event explorer.** One event at a time: who was hit, who serves as a control, and "
        "the event-study estimates with their pre-trend and placebo checks.\n"
        "- **Stress test.** A replayed, shifted or scaled event applied to today's lending "
        "map, with the interval and where its uncertainty comes from.\n"
        "- **Method.** Assumptions, data versions, negative results and known limits.")
with right:
    st.markdown("##### What this is not")
    st.markdown(
        "No number here is a loss, a default rate or a forecast for a named bank. The stress "
        "test is a research exercise on public district data, not a supervisory model or "
        "investment advice. Hypothetical scenarios are labelled on the map.")
