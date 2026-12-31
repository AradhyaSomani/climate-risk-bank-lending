"""Stress test: a scenario's footprint on today's lending map, and the change in credit and
deposits by bank group with its interval and the sources of its uncertainty."""

import pandas as pd
import streamlit as st

from cri.dashboard import data, figures, layers, preview, ui
from cri.dashboard import style as S

ui.header("Stress test", "What a repeat, or a worse version, of a past disaster would do",
          "Each scenario places an event footprint on today's lending map. Replays repeat an "
          "observed event; shifted, scaled and compound scenarios are hypothetical. The change "
          "in credit and deposits comes from the effects measured in the event study, so it "
          "always carries their interval.")
ui.caveat()

sc, sd, master = ui.table("scenarios"), ui.table("scenario_district"), ui.table("district_master")
results, panel = ui.table("stress_results"), ui.table("panel")
geo = ui.layer()
if sc is None or sd is None or master is None:
    ui.pending("No scenarios on this checkout", "Run <code>make stress</code>.")
    st.stop()

types = [t for t in S.SCENARIO_TYPES if t in set(sc.scenario_type)]
with st.container(horizontal=True, gap="medium", vertical_alignment="bottom"):
    kind = st.segmented_control("Scenario type", types, default=types[0],
                                format_func=S.SCENARIO_TYPES.get, required=True, key="st_kind")
    pool = sc[sc.scenario_type == kind]
    evs = ui.table("events")
    ev_names = {} if evs is None else dict(zip(evs.event_id, evs.name, strict=True))
    desc = sc.set_index("scenario_id").description

    def nice(s: str) -> str:
        text = desc[s]
        for k, v in ev_names.items():
            text = text.replace(k, v)
        return text.replace("_", " ")

    sid = st.selectbox("Scenario", pool.scenario_id.tolist(), key="st_id", width=520,
                       format_func=nice)
row = sc[sc.scenario_id == sid].iloc[0]
hypo = bool(row.hypothetical)

chips = ui.chip("Hypothetical", "hypo") if hypo else ui.chip("Replay of an observed event", "ok")
chips += ui.chip(f"Severity × {row.severity:g}", "wait")
chips += ui.chip(f"{row.n_districts} districts", "wait")
st.html(chips)
st.caption(f"**Assumptions.** {row.assumptions}")

fp = sd[sd.scenario_id == sid]
d = master[["district_id", "name", "state"]].merge(fp, on="district_id", how="left")
hz = str(row.hazard_type)
if "+" in hz:  # a compound scenario mixes flooded shares and wind speeds: rank within each
    wind = d.intensity > 1
    d.loc[wind, "intensity"] = d.loc[wind, "intensity"].rank(pct=True)
    d.loc[~wind & d.intensity.notna(), "intensity"] = d.loc[~wind & d.intensity.notna(),
                                                            "intensity"].rank(pct=True)
    ilabel = "Relative intensity"
elif hz == "flood":
    ilabel = "Flooded share"
else:
    ilabel = "Wind (kt)"

m, side = st.columns([5, 2], gap="medium")
with m:
    if fp.empty:
        ui.pending("No footprint yet", "This scenario has no districts: its source event has "
                   "no flood map yet (see the decision log for Kerala 2018).")
    elif geo is None:
        ui.pending("No district geometry", "The map needs the district master.")
    else:
        ui.plot(figures.footprint_map(geo, d, ilabel, hypo, layers.bounds(geo, fp.district_id)),
                key=f"stmap-{sid}")
with side:
    st.markdown("###### Lending in the footprint")
    if panel is not None and not fp.empty:
        q = pd.to_datetime(panel.quarter_end).max()
        p = panel[(pd.to_datetime(panel.quarter_end) == q) & (panel.bank_group == "all")
                  & (panel.sector == "all")]
        cards = []
        for mz in ["credit", "deposits"]:
            x = p[p.measure == mz]
            share = x[x.district_id.isin(fp.district_id)].amount_cr.sum() / x.amount_cr.sum()
            cards.append(ui.stat(f"India's {mz} booked here", S.pct(share, 1), f"{q:%b %Y}"))
        for c in cards:
            st.html(c)
        top = d[d.intensity.notna()].merge(p[p.measure == "credit"][["district_id",
                                                                     "amount_cr"]], how="left")
        top = top.nlargest(6, "amount_cr")
        st.caption("Largest lending centres in the footprint: "
                   + ", ".join(f"{t.name} ({S.crore(t.amount_cr)})" for t in top.itertuples()))
        beyond = int(fp.beyond_observed.sum())
        if beyond:
            st.warning(f"{beyond} districts get an intensity above anything in the event "
                       "catalogue, so their effect is extrapolated.", icon=":material/warning:")
    st.caption("This is exposure, not a change: it says how much lending sits inside the "
               "footprint, before any effect is applied.")

# --- results -------------------------------------------------------------------------------
st.space("small")
st.markdown("#### Change in credit and deposits")
published = data.result_status(results) == "published"
rows = results[results.scenario_id == sid] if published else None
show_preview = False
if not published:
    ui.pending("Stress results are not published yet",
               "They are built in Phase 4 from the event-study effects, which are still being "
               "estimated. When <code>stress_results.parquet</code> exists this section shows "
               "the median change by bank group and horizon with its interval, and how much of "
               "the uncertainty comes from the effect, the footprint, the exposure and the "
               "event generator.")
    show_preview = st.toggle("Preview the layout with illustrative numbers", key="st_preview")
elif rows is None or rows.empty:
    st.info("No results for this scenario yet.")

if show_preview or (rows is not None and not rows.empty):
    metrics = [x for x in S.METRICS if rows is None or x in set(rows.metric)]
    metric = st.segmented_control("Metric", metrics, default=metrics[0],
                                  format_func=S.METRICS.get, required=True, key="st_metric")
    if show_preview:
        r = preview.stress(sid, hypo, metric)
        ui.illustration_banner()
    else:
        r = rows[rows.metric == metric]
        # the rule: no number without its interval
        r = r.dropna(subset=["median", "lower", "upper"])
    unit = r.unit.iloc[0] if len(r) else "pct"
    a, b = st.columns([3, 2], gap="large")
    with a:
        lvl = int(r.interval_level.iloc[0] * 100) if len(r) else 90
        st.html(f'<div style="font-weight:600">{S.METRICS[metric]} '
                f"({'%' if unit == 'pct' else unit}), median and {lvl}% interval "
                + (ui.chip("Hypothetical scenario", "hypo") if hypo else "") + "</div>")
        fig = figures.stress_intervals(r, unit)
        if show_preview:
            figures.watermark(fig)
        ui.plot(fig, key="st_int")
    with b:
        st.html('<div style="font-weight:600">Where the uncertainty comes from</div>')
        h0 = r[r.horizon == r.horizon.min()]
        fig = figures.variance_bars(h0)
        if show_preview:
            figures.watermark(fig, "ILLUSTRATION")
        ui.plot(fig, key="st_var")
        first_h = S.HORIZONS.get(h0.horizon.iloc[0], "") if len(h0) else ""
        st.caption(f"Share of the interval's variance by source, {first_h.lower()}.")
    st.caption("Changes are relative to the path without the event. They are not losses or "
               "defaults, and not a forecast for any named bank.")
