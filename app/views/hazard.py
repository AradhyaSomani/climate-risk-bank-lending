"""Hazard map: district flood, cyclone and combined tiers under each score version."""

import pandas as pd
import streamlit as st

from cri.dashboard import data, figures, ui
from cri.dashboard import style as S

ui.header("Hazard map", "Which districts face the most flood and cyclone hazard",
          "Tiers are fixed percentiles of each district's score within India: high is the 75th "
          "to 90th percentile, very high the top 10%. Switch the score version to see how much "
          "the ranking depends on the method. Click a district, or search for one.")

scores, ind, master = ui.table("hazard_scores"), ui.table("hazard_indicators"), \
    ui.table("district_master")
geo = ui.layer()
if scores is None or master is None:
    ui.pending("Hazard scores are not built on this checkout",
               "Run <code>make hazard</code> (or <code>make dashboard-sample</code> for the toy "
               "data).")
    st.stop()

with st.container(horizontal=True, gap="medium", vertical_alignment="bottom"):
    hazard = st.segmented_control("Hazard", list(S.HAZARD_NAMES), default="combined",
                                  format_func=S.HAZARD_NAMES.get, required=True, key="hz_type")
    versions = [v for v in S.SCORE_VERSIONS
                if not scores[(scores.score_version == v) & (scores.hazard_type == hazard)].empty]
    if st.session_state.get("hz_version") not in versions:
        st.session_state["hz_version"] = "weighted" if "weighted" in versions else versions[0]
    version = st.segmented_control("Score version", versions, format_func=S.SCORE_VERSIONS.get,
                                   required=True, key="hz_version",
                                   help=" ".join(f"{S.SCORE_VERSIONS[v]}: {S.SCORE_HELP[v]}"
                                                 for v in versions))
    names = master.sort_values(["state", "name"])
    options = names.district_id.tolist()
    label = dict(zip(names.district_id, names.name + ", " + names.state, strict=True))
    st.selectbox("Find a district", options, index=None, format_func=label.get,
                 placeholder="Type a district name", key="hz_find", width=300,
                 on_change=lambda: st.session_state.update(
                     hz_selected=st.session_state["hz_find"]))

s = scores[(scores.score_version == version) & (scores.hazard_type == hazard)]
d = master[["district_id", "name", "state"]].merge(s[["district_id", "score", "tier"]],
                                                   how="left")

sel = st.session_state.get("hz_selected")
map_col, side = st.columns([5, 3], gap="medium")
with map_col:
    if geo is None:
        ui.pending("No district geometry", "The map needs data/processed/district_master.parquet "
                   "(or run <code>python -m cri.dashboard.layers</code>).")
    else:
        title = f"{S.HAZARD_NAMES[hazard]} tier"
        ev = ui.plot(figures.tier_map(geo, d, title, selected=sel), key=f"hzmap-{hazard}-{version}",
                     on_select="rerun", selection_mode="points")
        pts = (ev or {}).get("selection", {}).get("points", []) if ev else []
        clicked = int(pts[0]["location"]) if pts and pts[0].get("location") is not None \
            else None
        if clicked is not None and clicked != st.session_state.get("hz_last_click"):
            st.session_state["hz_last_click"] = clicked  # act on each click once
            st.session_state["hz_selected"] = clicked
            st.rerun()
    st.caption("Legend: tier and number of districts. Click a tier to hide it; scroll to "
               "zoom.")

with side:
    if sel is None:
        with st.container(border=True):
            st.markdown("**Pick a district**")
            st.caption("Click it on the map or type its name above to see its hazard "
                       "indicators, its tier under every score version and the events that "
                       "hit it.")
        # what moves when the method changes: share of districts whose tier differs
        st.markdown("###### How much the method matters")
        piv = scores[scores.hazard_type == hazard].pivot_table(index="district_id",
                                                               columns="score_version",
                                                               values="tier")
        comp = [v for v in data.COMPOSITE_VERSIONS if v in piv.columns]
        if len(comp) > 1:
            moved = (piv[comp].nunique(axis=1) > 1).mean()
            hi = piv[comp].isin(ui.high_tiers())
            disagree = (hi.any(axis=1) & ~hi.all(axis=1)).mean()
            ui.stats([ui.stat("Districts whose tier changes", S.pct(moved),
                              "between the composite versions"),
                      ui.stat("In or out of the high tiers", S.pct(disagree),
                              "depending on the version")])
    else:
        row = master[master.district_id == sel].iloc[0]
        st.markdown(f"### {row['name']}")
        st.caption(f"{row['state']} · Census 2011 district {sel}")
        allv = scores[scores.district_id == sel].pivot_table(index="hazard_type",
                                                              columns="score_version",
                                                              values="tier")
        vcols = [v for v in S.SCORE_VERSIONS if v in allv.columns]
        ui.html_table([""] + [S.SCORE_VERSIONS[v] for v in vcols], [
            [S.HAZARD_NAMES[h]] + [S.tier_label(allv.loc[h, v]) if pd.notna(allv.loc[h, v])
                                   else "-" for v in vcols]
            for h in S.HAZARD_NAMES if h in allv.index])
        if ind is not None and (ind.district_id == sel).any():
            r = ind[ind.district_id == sel].iloc[0]
            items = {
                "Flood events (GFD) per decade": f"{r.flood_events_per_decade:.1f}",
                "Worst flooded share": S.pct(r.flood_max_share, 1),
                "Low-lying share": S.pct(r.get("lowlying_share"), 1),
                "Cyclones within radius per decade": f"{r.cyclone_storms_per_decade:.1f}",
                "Strongest cyclone": (f"{r.cyclone_max_grade} · {r.cyclone_max_wind_kt:.0f} kt"
                                      if pd.notna(r.cyclone_max_grade) else "none within radius"),
                "Landfalls per decade": f"{r.cyclone_landfalls_per_decade:.2f}",
            }
            st.html('<dl class="cri-dl">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>"
                                                   for k, v in items.items()) + "</dl>")
        evs, ed = ui.table("events"), ui.table("event_district")
        st.markdown("###### Events in the catalogue")
        if evs is not None and ed is not None:
            e = data.district_events(sel, ed, evs)
            if e.empty:
                st.caption("None of the catalogue's events treated this district.")
            else:
                for x in e.itertuples():
                    st.markdown(f"- **{x.name}** ({pd.Timestamp(x.impact_quarter):%b %Y}): "
                                f"{x.role}")
        rec = ui.table("disaster_records")
        if rec is not None:
            r = rec[rec.district_id == sel]
            if len(r):
                st.caption(f"EM-DAT lists {r.disno.nunique()} disasters matched to this "
                           f"district ({', '.join(sorted(r.hazard_type.dropna().unique()))}).")
        st.button("Clear selection", icon=":material/close:", type="tertiary",
                  on_click=lambda: st.session_state.update(hz_selected=None, hz_find=None))
