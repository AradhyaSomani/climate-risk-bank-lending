"""Method: assumptions, data versions, what each number is and is not, negative results and
known data limits."""

import streamlit as st

from cri import config
from cri.dashboard import data, ui
from cri.dashboard import style as S

ui.header("Method", "How the numbers are made, and where they stop",
          "Every assumed number lives in a config file with its source or the word "
          "\u201cassumed\u201d. This page lists them, the data versions behind each table, the "
          "models that did not beat their baseline and the limits of the data.")

MODELS = {"susceptibility": "Flood susceptibility (2C)", "flood_cnn": "Sentinel-1 flood U-Net (2B)",
          "graph": "District graph model (2B)"}

t1, t2, t3, t4, t5 = st.tabs(["What the numbers are", "Assumptions", "Data versions",
                              "Negative results", "Known limits"])

with t1:
    ui.html_table(["Number", "What it is", "What it is not"], [
        ["Hazard tier", "A district's percentile band on a composite of flood or cyclone "
         "indicators (satellite flood history, cyclone tracks, terrain).",
         "A probability of disaster, or a measure of damage."],
        ["Exposure share", "The share of India's outstanding credit or deposits booked in "
         "districts of a hazard tier, with the range across score versions.",
         "Lending at risk of default, or borrowers' own location."],
        ["Event-study estimate", "The change in a district's log credit or deposits after an "
         "event, against matched controls, with its interval.",
         "A loss, a default rate, or an effect on any named bank."],
        ["Stress result", "The median change in credit or deposits by bank group if a "
         "scenario happened on today's lending map, with its interval and variance split.",
         "A forecast, a supervisory stress test, or investment advice."],
    ])
    st.caption(S.CAVEAT)

with t2:
    hz = config.load("hazard")
    ev = config.load("events")
    ex = config.load("exposure")
    cut = hz.get("score", {}).get("tier_cutoffs", [0.5, 0.75, 0.9])
    st.markdown("###### The rules that matter most")
    st.html('<dl class="cri-dl">'
            f"<dt>Tier cut-offs</dt><dd>percentiles {', '.join(f'{c:.0%}' for c in cut)} of the "
            "score (low, medium, high, very high)</dd>"
            f"<dt>High tiers</dt><dd>{', '.join(S.TIER_NAMES[t] for t in ex['high_tiers'])}</dd>"
            f"<dt>Flood treatment</dt><dd>over {ev['flood']['treated_share']:.0%} of the district "
            f"flooded; heavy over {ev['flood']['heavy_share']:.0%}</dd>"
            f"<dt>Cyclone treatment</dt><dd>track within {ev['cyclone']['treated_km']} km at "
            f"{ev['cyclone']['treated_grade']} or stronger; heavy within "
            f"{ev['cyclone']['heavy_km']} km at {ev['cyclone']['heavy_grade']}</dd>"
            f"<dt>Main events</dt><dd>{', '.join(ev['main_events'])}</dd>"
            f"<dt>Score version in tables</dt><dd>{ex['report_version']}</dd>"
            "</dl>")
    st.caption("Treatment rules were fixed by the pre-registration (tag prereg-v1) before any "
               "outcome was looked at.")
    st.markdown("###### Config files")
    for name in ["hazard", "events", "exposure", "scenarios", "stress", "panel"]:
        path = config.CONFIG_DIR / f"{name}.yaml"
        if path.exists():
            with st.expander(f"configs/{name}.yaml"):
                st.code(path.read_text(), language="yaml")

with t3:
    p = ui.provenance()
    tabs = ui.tables()
    dv = data.data_versions({k: v for k, v in tabs.items()})
    dv["status"] = dv.built.map({True: "built", False: "not built yet"})
    st.dataframe(dv[["table", "status", "rows", "data_version"]], hide_index=True,
                 width="stretch", column_config={
                     "table": "Table", "status": "Status", "rows": st.column_config.NumberColumn(
                         "Rows", format="localized"), "data_version": "Data version"})
    st.caption(f"Last pipeline step: {p.last_update or 'unknown'}. Release tags data-v1, "
               "exposure-v1, effects-v1 and stress-v1 are set when each phase is frozen.")

with t4:
    runs = ui.table("model_runs")
    st.markdown("Every model from scratch is tested against a simple baseline. A model that "
                "loses is reported and not used.")
    if runs is not None:
        last = runs.sort_values("created_at").groupby(["component", "metric"]).tail(1)
        last = last.assign(result=last.passed_gate.map({True: "Beat the baseline",
                                                        False: "Did not beat the baseline"}),
                           component=last.component.map(lambda c: MODELS.get(c, c)))
        st.dataframe(last[["component", "metric", "baseline_name", "baseline_score",
                           "model_score", "result"]], hide_index=True, width="stretch",
                     column_config={"component": "Model", "metric": "Metric",
                                    "baseline_name": "Baseline",
                                    "baseline_score": st.column_config.NumberColumn(
                                        "Baseline score", format="%.3f"),
                                    "model_score": st.column_config.NumberColumn(
                                        "Model score", format="%.3f"), "result": "Gate"})
        st.caption("AUC and IoU: higher is better. RMSE: lower is better.")
    st.markdown("- **District graph model** (Phase 2B D): neighbouring districts did not help "
                "forecast credit or deposit growth after a disaster; the gate fails for both "
                "(docs/eval_reports/graph_comparison.md).\n"
                "- Results of later models (state-space counterfactual, causal ML, the table "
                "extractor) are added here as their gates are run.")

with t5:
    st.markdown(
        "- **Booking location.** RBI counts a loan where it is sanctioned. Head offices in the "
        "six metro credit centres book loans used elsewhere; Mumbai's two districts hold about "
        "a fifth of India's credit (docs/00_location_basis.md).\n"
        "- **Series breaks.** September 2016 to March 2017 are missing and the definition of "
        "credit changes in 2017; from March 2023 only March figures are published "
        "(configs/panel.yaml).\n"
        "- **Mumbai's flood tier** is partly an artefact: its Census 2011 boundary reaches "
        "into the sea, so half its area counts as permanent water.\n"
        "- **Few events.** Seven events enter the main specification, so intervals are wide "
        "and leave-one-event-out results matter more than any single coefficient.\n"
        "- **Flood maps.** Kerala 2018 is not in the Global Flood Database; its footprint is "
        "mapped from Sentinel-1 radar. Uttarakhand 2013 has no footprint.\n"
        "- **Bank groups.** The district tables give all banks together; bank-group results "
        "need the Phase 2 E routes.")
