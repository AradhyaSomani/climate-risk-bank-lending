"""Event explorer: one event's footprint, its treated and control districts, and the
event-study estimates with their checks."""

import pandas as pd
import streamlit as st

from cri.dashboard import data, figures, layers, preview, ui
from cri.dashboard import style as S

ui.header("Event explorer", "What happened to lending after each disaster",
          "Pick an event to see which districts it hit, which serve as controls, and the "
          "event-study estimates for credit and deposits with their pre-trend and placebo "
          "checks.")
ui.caveat()

events, ed, master = ui.table("events"), ui.table("event_district"), ui.table("district_master")
effects, path = ui.table("effects"), ui.table("effects_path")
geo = ui.layer()
if events is None or ed is None or master is None:
    ui.pending("The event catalogue is not built on this checkout",
               "Run <code>make events</code>.")
    st.stop()

events = events.assign(impact_quarter=pd.to_datetime(events.impact_quarter)) \
    .sort_values("impact_quarter")
names = dict(zip(events.event_id, events.name, strict=True))


def label(eid: str) -> str:
    r = events[events.event_id == eid].iloc[0]
    return f"{r['name']} · {r.impact_quarter:%b %Y} · {r.states.replace(';', ', ')}"


with st.container(horizontal=True, gap="medium", vertical_alignment="bottom"):
    kind = st.segmented_control("Hazard", ["all", "flood", "cyclone"], default="all",
                                format_func={"all": "All", "flood": "Floods",
                                             "cyclone": "Cyclones"}.get, required=True,
                                key="ev_kind")
    pool = events if kind == "all" else events[events.hazard_type == kind]
    eid = st.selectbox("Event", pool.event_id.tolist(), format_func=label, key="ev_id",
                       width=460)
ev = events[events.event_id == eid].iloc[0]
roles = data.event_districts(eid, ed, master)
n = roles.role.value_counts()

chips = ui.chip(S.HAZARD_NAMES[ev.hazard_type], "wait") + ui.chip(
    f"Impact quarter {ev.impact_quarter:%b %Y}", "wait")
no_fp = str(ev.source).startswith("no footprint")
chips += ui.chip("No footprint yet", "hypo") if no_fp else ui.chip("Footprint mapped", "ok")
st.html(chips)
ui.stats([ui.stat("Heavily treated", str(n.get("Heavily treated", 0)), "districts"),
          ui.stat("Treated", str(n.get("Treated", 0) + n.get("Heavily treated", 0)),
                  "districts, heavily treated included"),
          ui.stat("Excluded buffer", str(n.get("Excluded buffer", 0)),
                  "districts kept out of the controls"),
          ui.stat("Candidate controls", str(n.get("Candidate control", 0)),
                  "districts Phase 3 matches from")])

m, side = st.columns([5, 2], gap="medium")
with m:
    if geo is None:
        ui.pending("No district geometry", "The map needs the district master.")
    else:
        hit = roles[roles.role.isin(["Treated", "Heavily treated"])].district_id
        if hit.empty:
            hit = roles[roles.role == "Excluded buffer"].district_id
        ui.plot(figures.role_map(geo, roles, layers.bounds(geo, hit)), key=f"evmap-{eid}")
with side:
    st.markdown("###### Who is who")
    for role, color in S.ROLE_COLORS.items():
        st.html(f'<div class="cri-legend" style="margin-bottom:.35rem"><span class="cri-swatch" '
                f'style="background:{color}"></span><b style="color:#0b0b0b">{role}</b><br>'
                f'{S.ROLE_HELP[role]}</div>')
    st.markdown("###### The event")
    st.html('<dl class="cri-dl">'
            f"<dt>Dates</dt><dd>{pd.Timestamp(ev.start_date):%d %b %Y}"
            + (f" to {pd.Timestamp(ev.end_date):%d %b %Y}" if pd.notna(ev.end_date) else "")
            + f"</dd><dt>States</dt><dd>{ev.states.replace(';', ', ')}</dd>"
            f"<dt>Source</dt><dd>{ev.source}</dd>"
            + (f"<dt>EM-DAT</dt><dd>{ev.emdat_id}</dd>" if pd.notna(ev.emdat_id) else "")
            + "</dl>")

# --- estimates ----------------------------------------------------------------------------
st.space("small")
st.markdown("#### Event-study estimates")
published = data.result_status(effects) == "published"
rows = effects[effects.event_id == eid] if published else None
show_preview = False
if not published:
    ui.pending("Estimates are not published yet",
               "The event study (Phase 3) is running under the pre-registration. When its "
               "tables are built (<code>effects.parquet</code>), this section shows the "
               "estimate for every quarter around the event, with its interval, the "
               "pre-trend test and the placebo checks.")
    show_preview = st.toggle("Preview the layout with illustrative numbers", key="ev_preview")
elif rows is None or rows.empty:
    st.info(f"No estimates for {ev['name']}. It may have failed the completeness or power "
            "rule of the pre-registration (docs/eval_reports/power_check.md).")

if published and rows is not None and not rows.empty or show_preview:
    outcomes = [o for o in S.OUTCOMES if rows is None or o in set(rows.outcome)]
    with st.container(horizontal=True, gap="medium", vertical_alignment="bottom"):
        outcome = st.segmented_control("Outcome", outcomes, default=outcomes[0],
                                       format_func=S.OUTCOMES.get, required=True,
                                       key="ev_outcome")
        if rows is not None:
            ests = [e for e in S.ESTIMATORS if e in set(rows.estimator)] + sorted(
                set(rows.estimator) - set(S.ESTIMATORS))
            est = st.selectbox("Estimator", ests, format_func=lambda e: S.ESTIMATORS.get(e, e),
                               key="ev_est", width=280)
        else:
            est = "callaway_santanna"
    if show_preview:
        r = preview.effects(eid, outcome, est)
        ui.illustration_banner()
    else:
        r = rows[(rows.outcome == outcome) & (rows.estimator == est)]
    spec_col = "spec" in r.columns
    main = r[r.spec == "main"] if spec_col else r
    if path is not None and not show_preview:
        p = path[(path.event_id == eid) & (path.outcome == outcome) & (path.estimator == est)]
        if "spec" in p.columns:
            p = p[p.spec == "main"]
        plot_rows = pd.concat([p.rename(columns={"k": "window_start"}).assign(
            window_end=lambda x: x.window_start, ci_level=0.95), main[main.window_start
                                                                     != main.window_end]])
    else:
        plot_rows = main
    left, right = st.columns([5, 2], gap="medium")
    with left:
        fig = figures.event_study(plot_rows)
        if show_preview:
            figures.watermark(fig)
        ui.plot(fig, key="ev_plot")
        unit = "log points" if outcome.startswith("log") else "percentage points"
        st.caption(f"Estimates in {unit} relative to the quarter before the event, with "
                   f"{int(plot_rows.ci_level.dropna().iloc[0] * 100) if len(plot_rows) else 95}% "
                   "intervals. Shaded box: the pooled window.")
    with right:
        st.markdown("###### Headline window")
        win = main[main.window_start != main.window_end]
        if "primary" in main.columns and main.primary.astype(bool).any():
            win = main[main.primary.astype(bool)]
        for w in win.itertuples():
            tag = " (illustration)" if show_preview else ""
            st.html(ui.stat(f"Quarters {w.window_start} to {w.window_end}{tag}",
                            f"{w.estimate:+.3f}",
                            f"{w.ci_level:.0%} interval <b>{w.ci_low:+.3f} to "
                            f"{w.ci_high:+.3f}</b><br>{w.n_treated} treated, {w.n_control} "
                            "controls"))
        st.markdown("###### Checks")
        pre = main.pre_trend_p.dropna()
        pre_txt = f"p = {pre.iloc[0]:.2f}" if len(pre) else "not reported"
        st.html(f'<dl class="cri-dl"><dt>Pre-trend test</dt><dd>{pre_txt}</dd></dl>')
        if spec_col:
            checks = r[r.spec != "main"]
            if not checks.empty:
                c = checks[checks.window_start != checks.window_end][
                    ["spec", "estimate", "ci_low", "ci_high"]].copy()
                c["interval"] = c.apply(lambda x: f"{x.ci_low:+.3f} to {x.ci_high:+.3f}",
                                        axis=1)
                st.dataframe(c[["spec", "estimate", "interval"]], hide_index=True,
                             width="stretch", column_config={
                                 "spec": "Check", "estimate": st.column_config.NumberColumn(
                                     "Estimate", format="%+.3f")})
        else:
            st.caption("Placebo and leave-one-out checks appear here with the results.")
