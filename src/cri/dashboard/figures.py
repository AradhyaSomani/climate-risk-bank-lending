"""Plotly figures for the dashboard, all in one style.

Rules every figure follows (task list, Phase 5 B design rules):
- an estimate is never drawn without its interval;
- a hypothetical scenario says so on the map itself;
- anything drawn from illustrative rows carries a watermark across the plot.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from cri.dashboard import style as S

FONT = "Source Sans Pro, Source Sans 3, -apple-system, Segoe UI, sans-serif"
INDIA = {"lat": 22.6, "lon": 82.6, "zoom": 3.62}
MAP_STYLE = "white-bg"  # no tiles: works offline and opens fast


def _base(fig: go.Figure, height: int, **layout) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=12, r=16, t=36, b=12),
        font=dict(family=FONT, size=13, color=S.INK),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="white", bordercolor=S.MUTED, font=dict(family=FONT, size=13,
                                                                          color=S.INK)),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0,
                    font=dict(size=12, color=S.INK2), bgcolor="rgba(0,0,0,0)"),
        **layout)
    fig.update_xaxes(gridcolor=S.GRID, zeroline=False, linecolor=S.BASELINE, automargin=True,
                     tickfont=dict(color=S.INK2, size=12), title_font=dict(color=S.INK2,
                                                                            size=12))
    fig.update_yaxes(gridcolor=S.GRID, zeroline=False, linecolor=S.BASELINE, automargin=True,
                     tickfont=dict(color=S.INK2, size=12), title_font=dict(color=S.INK2,
                                                                            size=12))
    return fig


def watermark(fig: go.Figure, text: str = "ILLUSTRATION · NOT A RESULT") -> go.Figure:
    """Diagonal label across the whole plot, for figures drawn from made-up rows."""
    fig.add_annotation(text=text, xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False,
                       textangle=-18, opacity=0.16, font=dict(size=44, color=S.INK,
                                                              family=FONT))
    return fig


def _map_view(bbox: tuple[float, float, float, float] | None, pad: float = 0.6,
              width_px: int = 640, height_px: int = 480) -> dict:
    """Centre and zoom that fit `bbox` (MapLibre: 512 px per 360 degrees at zoom 0)."""
    if bbox is None:
        return dict(center=dict(lat=INDIA["lat"], lon=INDIA["lon"]), zoom=INDIA["zoom"])
    minx, miny, maxx, maxy = bbox
    lat = (miny + maxy) / 2
    w = max(maxx - minx, 0.4) * (1 + 2 * pad)
    h = max(maxy - miny, 0.4) * (1 + 2 * pad) / math.cos(math.radians(lat))
    zoom = min(math.log2(width_px * 360 / (512 * w)), math.log2(height_px * 360 / (512 * h)))
    return dict(center=dict(lat=lat, lon=(minx + maxx) / 2), zoom=max(3.4, min(8.5, zoom)))


def _map_layout(fig: go.Figure, height: int, bbox=None) -> go.Figure:
    fig.update_layout(map=dict(style=MAP_STYLE, **_map_view(bbox)),
                      uirevision=str(bbox))  # keep the reader's pan and zoom between reruns
    fig = _base(fig, height, clickmode="event+select", dragmode="pan")
    fig.update_layout(margin=dict(l=0, r=0, t=30, b=0))
    return fig


def tier_map(geojson: dict, df: pd.DataFrame, title_value: str, height: int = 640,
             selected: int | None = None) -> go.Figure:
    """Districts coloured by hazard tier. `df` has district_id, name, state, tier, score.
    One trace per tier, so the legend names the tiers and toggles them."""
    fig = go.Figure()
    d = df.copy()
    d["tier"] = d["tier"].fillna(0).astype(int)
    for t in [1, 2, 3, 4, 0]:
        g = d[d.tier == t]
        if g.empty:
            continue
        color = S.TIER_RAMP[t - 1] if t else S.NO_DATA
        fig.add_trace(go.Choroplethmap(
            geojson=geojson, featureidkey="properties.district_id",
            locations=g.district_id, z=np.ones(len(g)),
            colorscale=[[0, color], [1, color]], showscale=False,
            marker=dict(line=dict(width=0.4, color="white"), opacity=0.92),
            name=f"{S.tier_label(t)} · {len(g)}", showlegend=True,
            customdata=np.stack([g["name"], g["state"], g["score"].round(3)], axis=-1),
            hovertemplate=("<b>%{customdata[0]}</b>, %{customdata[1]}<br>"
                           f"{title_value}: <b>{S.tier_label(t)}</b><br>"
                           "Score %{customdata[2]}<extra></extra>"),
            selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=0.92)),
        ))
    if selected is not None:
        _outline(fig, geojson, [selected])
    return _map_layout(fig, height)


def _outline(fig: go.Figure, geojson: dict, ids: list[int], color: str = S.INK) -> None:
    """Draw a dark outline round the given districts (the reader's selection)."""
    feats = [f for f in geojson["features"] if f["properties"]["district_id"] in set(ids)]
    if not feats:
        return
    fig.add_trace(go.Choroplethmap(
        geojson={"type": "FeatureCollection", "features": feats},
        featureidkey="properties.district_id", locations=[f["properties"]["district_id"]
                                                          for f in feats],
        z=np.ones(len(feats)), colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
        showscale=False, marker=dict(line=dict(width=2.2, color=color)), hoverinfo="skip",
        showlegend=False, name="selected"))


def role_map(geojson: dict, df: pd.DataFrame, bbox=None, height: int = 520) -> go.Figure:
    """An event's districts by role: heavily treated, treated, excluded buffer, control."""
    fig = go.Figure()
    for role, color in S.ROLE_COLORS.items():
        g = df[df.role == role]
        if g.empty:
            continue
        detail = np.where(g.flooded_share.notna(),
                          "Flooded share " + (100 * g.flooded_share).round(1).astype(str) + "%",
                          np.where(g.track_dist_km.notna(),
                                   "Track " + g.track_dist_km.round(0).astype("Int64")
                                   .astype(str) + " km away", ""))
        fig.add_trace(go.Choroplethmap(
            geojson=geojson, featureidkey="properties.district_id", locations=g.district_id,
            z=np.ones(len(g)), colorscale=[[0, color], [1, color]], showscale=False,
            marker=dict(line=dict(width=0.4, color="white"), opacity=0.95), name=role,
            customdata=np.stack([g["name"], g["state"], detail], axis=-1),
            hovertemplate=(f"<b>%{{customdata[0]}}</b>, %{{customdata[1]}}<br>{role}"
                           "<br>%{customdata[2]}<extra></extra>")))
    return _map_layout(fig, height, bbox)


def footprint_map(geojson: dict, df: pd.DataFrame, intensity_label: str, hypothetical: bool,
                  bbox=None, height: int = 520) -> go.Figure:
    """A scenario's footprint shaded by intensity; every other district grey. A hypothetical
    scenario is labelled on the map itself."""
    fig = go.Figure()
    rest = df[df.intensity.isna()]
    fig.add_trace(go.Choroplethmap(
        geojson=geojson, featureidkey="properties.district_id", locations=rest.district_id,
        z=np.ones(len(rest)), colorscale=[[0, S.NO_DATA], [1, S.NO_DATA]], showscale=False,
        marker=dict(line=dict(width=0.3, color="white")), hoverinfo="skip", name="Not hit",
        showlegend=False))
    hit = df[df.intensity.notna()]
    if not hit.empty:
        fig.add_trace(go.Choroplethmap(
            geojson=geojson, featureidkey="properties.district_id", locations=hit.district_id,
            z=hit.intensity, colorscale=[[0, "#fbd3bd"], [0.5, "#f08a55"], [1, "#a63a10"]],
            marker=dict(line=dict(width=0.5, color="white"), opacity=0.95),
            colorbar=dict(title=dict(text=intensity_label, font=dict(size=12, color=S.INK2)),
                          thickness=10, len=0.5, x=0.99, xanchor="right", y=0.04,
                          yanchor="bottom", tickfont=dict(size=11, color=S.INK2),
                          outlinewidth=0, bgcolor="rgba(255,255,255,0.8)"),
            customdata=np.stack([hit["name"], hit["state"],
                                 np.where(hit.beyond_observed, "Beyond anything observed",
                                          "")], axis=-1),
            hovertemplate=("<b>%{customdata[0]}</b>, %{customdata[1]}<br>"
                           f"{intensity_label}: %{{z:.3g}}<br>%{{customdata[2]}}<extra></extra>"),
            name="Footprint", showlegend=False))
    fig = _map_layout(fig, height, bbox)
    if hypothetical:
        fig.add_annotation(
            text="<b>HYPOTHETICAL SCENARIO</b><br>not an observed event", xref="paper",
            yref="paper", x=0.015, y=0.975, xanchor="left", yanchor="top", showarrow=False,
            align="left", width=190, bgcolor="#fff4d6", bordercolor="#d28e05", borderwidth=1.5,
            borderpad=7, font=dict(size=13, color="#5c3d00", family=FONT))
    return fig


def tier_bars(shares: pd.DataFrame, ranges: pd.DataFrame | None, height: int = 260
              ) -> go.Figure:
    """Share of the amount in each tier (horizontal), with the range across score versions
    as a whisker. `shares`: tier, share; `ranges`: tier, low, high."""
    d = shares.sort_values("tier")
    if ranges is not None:
        d = d.merge(ranges, on="tier", how="left")
    fig = go.Figure(go.Bar(
        y=[S.tier_label(t) for t in d.tier], x=d.share, orientation="h",
        marker=dict(color=[S.TIER_RAMP[int(t) - 1] for t in d.tier], cornerradius=4,
                    line=dict(width=0)),
        error_x=None if ranges is None else dict(
            type="data", symmetric=False, array=(d.high - d.share).clip(lower=0),
            arrayminus=(d.share - d.low).clip(lower=0), color=S.INK2, thickness=1.4, width=5),
        customdata=np.stack([d.get("low", d.share), d.get("high", d.share)], axis=-1),
        hovertemplate=("%{y}: <b>%{x:.1%}</b><br>Across score versions "
                       "%{customdata[0]:.1%} to %{customdata[1]:.1%}<extra></extra>")))
    end = d[["share", "high"]].max(axis=1) if "high" in d.columns else d.share
    fig.add_trace(go.Scatter(  # value labels just past the whisker, never on top of it
        x=end + 0.012 * float(end.max()) + 0.004, y=[S.tier_label(t) for t in d.tier], mode="text",
        text=[S.pct(v) for v in d.share], textposition="middle right",
        textfont=dict(color=S.INK, size=13), hoverinfo="skip", cliponaxis=False))
    fig = _base(fig, height, bargap=0.38, showlegend=False)
    fig.update_xaxes(tickformat=".0%", range=[0, max(0.1, float(end.max()) * 1.25)],
                     showgrid=True)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def trend(series: pd.DataFrame, band: pd.DataFrame | None, breaks: list[pd.Timestamp],
          color: str, name: str, height: int = 300,
          band_name: str = "Range across score versions") -> go.Figure:
    """High-tier share over time with the range across score versions as a band, and a
    dashed line at each series break. The gap from Sep 2016 to Mar 2017 stays a gap."""
    s = series.sort_values("quarter_end")
    fig = go.Figure()
    if band is not None and not band.empty:
        b = band.sort_values("quarter_end")
        fig.add_trace(go.Scatter(x=b.quarter_end, y=b.high, mode="lines", line=dict(width=0),
                                 hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scatter(x=b.quarter_end, y=b.low, mode="lines", line=dict(width=0),
                                 fill="tonexty", fillcolor=_alpha(color, 0.16),
                                 name=band_name, hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=s.quarter_end, y=s.share, mode="lines+markers", name=name,
        line=dict(color=color, width=2), marker=dict(size=5, color=color),
        connectgaps=False, hovertemplate="%{x|%b %Y}: <b>%{y:.1%}</b><extra></extra>"))
    for b in breaks:
        fig.add_vline(x=b, line=dict(color=S.INK2, width=1, dash="dot"))
        fig.add_annotation(x=b, y=1, yref="paper", text="series break", showarrow=False,
                           xanchor="left", yanchor="top", xshift=3,
                           font=dict(size=11, color=S.INK2))
    fig = _base(fig, height, hovermode="x unified")
    fig.update_layout(legend=dict(entrywidth=170, entrywidthmode="pixels"))
    fig.update_yaxes(tickformat=".0%")
    return fig


def _alpha(hex_color: str, a: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{a})"


def range_dots(d: pd.DataFrame, label_col: str, color: str, height: int = 260,
               range_name: str = "Across score versions") -> go.Figure:
    """One row per category: the value as a dot and its range as a bar (sector shares)."""
    d = d.sort_values("share")
    fig = go.Figure()
    for row in d.itertuples():
        fig.add_trace(go.Scatter(x=[row.low, row.high], y=[getattr(row, label_col)] * 2,
                                 mode="lines", line=dict(color=_alpha(color, 0.35), width=8),
                                 hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(
        x=d.share, y=d[label_col], mode="markers", showlegend=False,
        marker=dict(size=11, color=color, line=dict(width=2, color="white")),
        customdata=np.stack([d.low, d.high], axis=-1),
        hovertemplate=("%{y}: <b>%{x:.1%}</b><br>" + range_name + " %{customdata[0]:.1%} "
                       "to %{customdata[1]:.1%}<extra></extra>")))
    end = d[["share", "high"]].max(axis=1)
    fig.add_trace(go.Scatter(  # the value past the end of its range, never on top of it
        x=end + 0.015, y=d[label_col], mode="text", text=[S.pct(v) for v in d.share],
        textposition="middle right", textfont=dict(size=12, color=S.INK), hoverinfo="skip",
        showlegend=False, cliponaxis=False))
    fig = _base(fig, height)
    fig.update_xaxes(tickformat=".0%", range=[0, min(1.1, max(0.1, float(end.max()) * 1.2))])
    fig.update_yaxes(showgrid=False)
    return fig


def event_study(rows: pd.DataFrame, height: int = 360) -> go.Figure:
    """Estimates by event-time window with their intervals. A one-quarter window is a dot
    with a vertical interval; a longer window is a horizontal segment with a shaded box."""
    fig = go.Figure()
    fig.add_hline(y=0, line=dict(color=S.BASELINE, width=1.2))
    fig.add_vline(x=-0.5, line=dict(color=S.INK2, width=1, dash="dot"))
    fig.add_annotation(x=-0.5, y=1, yref="paper", text="event", showarrow=False,
                       xanchor="left", xshift=3, yanchor="top", font=dict(size=11,
                                                                          color=S.INK2))
    one = rows[rows.window_start == rows.window_end].sort_values("window_start")
    if not one.empty:
        pre = one.window_start < 0
        for mask, color, nm in [(pre, S.INK2, "Before the event"),
                                (~pre, S.ACCENT, "After the event")]:
            g = one[mask]
            if g.empty:
                continue
            fig.add_trace(go.Scatter(
                x=g.window_start, y=g.estimate, mode="markers", name=nm,
                marker=dict(size=9, color=color, line=dict(width=2, color="white")),
                error_y=dict(type="data", symmetric=False, array=g.ci_high - g.estimate,
                             arrayminus=g.estimate - g.ci_low, color=color, thickness=1.6,
                             width=0),
                customdata=np.stack([g.ci_low, g.ci_high, g.ci_level * 100], axis=-1),
                hovertemplate=("Quarter %{x}: <b>%{y:.3f}</b><br>%{customdata[2]:.0f}% "
                               "interval %{customdata[0]:.3f} to %{customdata[1]:.3f}"
                               "<extra></extra>")))
    for r in rows[rows.window_start != rows.window_end].itertuples():
        x0, x1 = r.window_start - 0.4, r.window_end + 0.4
        fig.add_shape(type="rect", x0=x0, x1=x1, y0=r.ci_low, y1=r.ci_high,
                      fillcolor=_alpha(S.ACCENT, 0.14), line=dict(width=0))
        fig.add_trace(go.Scatter(
            x=[x0, x1], y=[r.estimate] * 2, mode="lines", line=dict(color=S.ACCENT, width=2.5),
            name=f"Quarters {r.window_start} to {r.window_end}", showlegend=False,
            hovertemplate=(f"Quarters {r.window_start} to {r.window_end}: <b>{r.estimate:.3f}"
                           f"</b><br>{r.ci_level:.0%} interval {r.ci_low:.3f} to "
                           f"{r.ci_high:.3f}<extra></extra>")))
    fig = _base(fig, height)
    fig.update_xaxes(title_text="Quarters relative to the event", dtick=1)
    return fig


def stress_intervals(rows: pd.DataFrame, unit: str, height: int = 320) -> go.Figure:
    """Median and interval of the change, one row per bank group, one panel per horizon."""
    from plotly.subplots import make_subplots

    hz = [h for h in S.HORIZONS if h in set(rows.horizon)]
    fig = make_subplots(rows=1, cols=len(hz), shared_yaxes=True, horizontal_spacing=0.04,
                        subplot_titles=[S.HORIZONS[h] for h in hz])
    groups = [g for g in S.BANK_GROUPS if g in set(rows.bank_group)]
    labels = {g: S.BANK_GROUPS[g].replace(" scheduled commercial banks", " banks")
              for g in groups}
    for i, h in enumerate(hz, start=1):
        d = rows[rows.horizon == h].set_index("bank_group").reindex(groups).dropna(
            subset=["median"])
        y = [labels[g] for g in d.index]
        fig.add_trace(go.Scatter(
            x=d["median"], y=y, mode="markers", showlegend=False,
            marker=dict(size=10, color=S.ACCENT, line=dict(width=2, color="white")),
            error_x=dict(type="data", symmetric=False, array=d.upper - d["median"],
                         arrayminus=d["median"] - d.lower, color=S.ACCENT, thickness=2,
                         width=0),
            customdata=np.stack([d.lower, d.upper, d.interval_level * 100], axis=-1),
            hovertemplate=(f"%{{y}}<br>Median <b>%{{x:.2f}}{S.UNITS.get(unit, '')}</b><br>"
                           "%{customdata[2]:.0f}% interval %{customdata[0]:.2f} to "
                           "%{customdata[1]:.2f}<extra></extra>")), row=1, col=i)
        fig.add_vline(x=0, line=dict(color=S.BASELINE, width=1.2), row=1, col=i)
    fig = _base(fig, height)
    fig.update_annotations(font=dict(size=12, color=S.INK2))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def variance_bars(rows: pd.DataFrame, height: int = 220) -> go.Figure:
    """Share of the interval's variance from each source, per bank group (100% bars)."""
    groups = [g for g in S.BANK_GROUPS if g in set(rows.bank_group)]
    d = rows.set_index("bank_group").reindex(groups)
    y = [S.BANK_GROUPS[g].replace(" scheduled commercial banks", " banks") for g in groups]
    fig = go.Figure()
    for col, (name, color) in S.VAR_SOURCES.items():
        if col not in d.columns:
            continue
        fig.add_trace(go.Bar(y=y, x=d[col].fillna(0), orientation="h", name=name,
                             marker=dict(color=color, line=dict(width=2, color="white")),
                             hovertemplate=f"{name}: <b>%{{x:.0%}}</b><extra></extra>"))
    fig = _base(fig, height, barmode="stack", bargap=0.35)
    fig.update_layout(legend=dict(traceorder="normal", entrywidth=130,
                                  entrywidthmode="pixels"))
    fig.update_xaxes(tickformat=".0%", range=[0, 1])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig
