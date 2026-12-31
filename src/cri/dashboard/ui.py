"""Streamlit building blocks shared by the pages in app/: cached loaders, the page header,
the caveat strip, stat cards, empty states and the footer."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from cri import config
from cri.dashboard import data, layers
from cri.dashboard import style as S

CSS = """
<style>
:root { --cri-ink:#0b0b0b; --cri-ink2:#52514e; --cri-line:#e4e3df; --cri-card:#ffffff;
        --cri-accent:#1c5cab; }
.block-container { padding-top: 4.6rem; padding-bottom: 2rem; max-width: 1320px; }
h1 { letter-spacing: -0.02em; }
.cri-eyebrow { font-size: .78rem; font-weight: 600; letter-spacing: .08em;
               text-transform: uppercase; color: var(--cri-accent); margin-bottom: .1rem; }
.cri-title { font-size: 2.05rem; font-weight: 700; letter-spacing: -0.02em; line-height: 1.15;
             color: var(--cri-ink); margin: 0 0 .35rem 0; }
.cri-lede { font-size: 1.05rem; color: var(--cri-ink2); max-width: 62rem; margin: 0; }
.cri-caveat { display:flex; gap:.6rem; align-items:flex-start; font-size:.86rem;
              color: var(--cri-ink2); background:#f4f3ef; border-radius:10px;
              padding:.55rem .8rem; margin:.2rem 0 .4rem 0; }
.cri-caveat b { color: var(--cri-ink); font-weight:600; }
.cri-stat { background: var(--cri-card); border: 1px solid var(--cri-line); border-radius: 14px;
            padding: .85rem 1rem .8rem 1rem; height: 100%; }
.cri-stat .lab { font-size: .82rem; color: var(--cri-ink2); margin-bottom: .2rem; }
.cri-stat .val { font-size: 1.85rem; font-weight: 700; letter-spacing: -0.02em;
                 color: var(--cri-ink); line-height: 1.1; }
.cri-stat .note { font-size: .8rem; color: var(--cri-ink2); margin-top: .25rem; }
.cri-pending { border: 1.5px dashed #c9c8c3; border-radius: 14px; padding: 1.4rem 1.4rem;
               background: repeating-linear-gradient(135deg, #fbfbf9, #fbfbf9 10px,
               #f6f5f1 10px, #f6f5f1 20px); }
.cri-pending .t { font-weight: 700; font-size: 1.05rem; color: var(--cri-ink); }
.cri-pending .b { color: var(--cri-ink2); font-size: .92rem; margin-top: .3rem; }
.cri-illustration { background:#fff4d6; border:1.5px solid #d28e05; color:#5c3d00;
                    border-radius:10px; padding:.6rem .85rem; font-size:.9rem; }
.cri-chip { display:inline-block; font-size:.75rem; font-weight:600; border-radius:999px;
            padding:.12rem .55rem; margin-right:.3rem; border:1px solid transparent; }
.cri-chip.ok { background:#e6f4ea; color:#14532d; border-color:#b7dfc2; }
.cri-chip.wait { background:#f1f0ec; color:#52514e; border-color:#dcdbd6; }
.cri-chip.hypo { background:#fff4d6; color:#5c3d00; border-color:#f0cf7a; }
.cri-footer { margin-top: 2.2rem; padding-top: .8rem; border-top: 1px solid var(--cri-line);
              font-size: .8rem; color: var(--cri-ink2); display:flex; flex-wrap:wrap;
              gap: .35rem 1.4rem; }
.cri-footer b { color: var(--cri-ink); font-weight: 600; }
.cri-dl { display:grid; grid-template-columns: max-content 1fr; gap:.25rem 1rem;
          font-size:.9rem; margin:0 !important; padding:0 !important; }
.cri-dl dt, .cri-dl dd { margin:0 !important; padding:0 !important; }
.cri-dl dt { color: var(--cri-ink2); } .cri-dl dd { margin:0; color: var(--cri-ink);
          font-variant-numeric: tabular-nums; }
.cri-table { width:100%; border-collapse:collapse; font-size:.92rem; }
.cri-table th { text-align:left; font-weight:600; color: var(--cri-ink2); font-size:.82rem;
                border-bottom:1px solid var(--cri-line); padding:.45rem .6rem; }
.cri-table td { vertical-align:top; border-bottom:1px solid var(--cri-line);
                padding:.55rem .6rem; color: var(--cri-ink); }
.cri-table td:first-child { font-weight:600; white-space:nowrap; }
.cri-legend { font-size:.8rem; color: var(--cri-ink2); }
.cri-swatch { display:inline-block; width:.8rem; height:.8rem; border-radius:3px;
              vertical-align:-1px; margin-right:.3rem; }
</style>
"""


def setup() -> None:
    st.html(CSS)


# --- cached data --------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def tables() -> dict[str, pd.DataFrame | None]:
    out = {name: data.read(name) for name in data.TABLES}
    for name in data.RESULTS:  # results are never taken from the samples
        if data.source_kind() == "sample":
            out[name] = None
    return out


def table(name: str) -> pd.DataFrame | None:
    return tables()[name]


@st.cache_data(show_spinner=False)
def layer() -> dict | None:
    return layers.sample_layer() if data.source_kind() == "sample" else layers.load()


@st.cache_data(show_spinner=False)
def tier_shares(exclude_metros: bool = False) -> pd.DataFrame | None:
    panel, scores = table("panel"), table("hazard_scores")
    if panel is None or scores is None:
        return None
    ex = data.exposure_cfg()["metro_hq"] if exclude_metros else ()
    return data.tier_shares(panel, scores, ex)


@st.cache_data(show_spinner=False)
def provenance() -> data.Provenance:
    return data.provenance(table("panel"))


# --- pieces -------------------------------------------------------------------------------

def header(eyebrow: str, title: str, lede: str) -> None:
    st.html(f'<div class="cri-eyebrow">{html.escape(eyebrow)}</div>'
            f'<div class="cri-title">{html.escape(title)}</div>'
            f'<p class="cri-lede">{lede}</p>')


def caveat() -> None:
    st.html(f'<div class="cri-caveat"><span>ⓘ</span><span><b>Read with care.</b> '
            f'{html.escape(S.CAVEAT)}</span></div>')


def stat(label: str, value: str, note: str = "") -> str:
    return (f'<div class="cri-stat"><div class="lab">{html.escape(label)}</div>'
            f'<div class="val">{html.escape(value)}</div>'
            f'<div class="note">{note}</div></div>')


def stats(cards: list[str]) -> None:
    cols = st.columns(len(cards))
    for c, card in zip(cols, cards, strict=True):
        c.html(card)


def chip(text: str, kind: str = "ok") -> str:
    return f'<span class="cri-chip {kind}">{html.escape(text)}</span>'


def html_table(header: list[str], rows: list[list[str]]) -> None:
    """A plain table whose cells wrap (st.dataframe truncates long text)."""
    head = "".join(f"<th>{html.escape(h)}</th>" for h in header)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
                   for r in rows)
    st.html(f'<table class="cri-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
            "</table>")


def pending(title: str, body: str) -> None:
    st.html(f'<div class="cri-pending"><div class="t">{html.escape(title)}</div>'
            f'<div class="b">{body}</div></div>')


def illustration_banner() -> None:
    st.html('<div class="cri-illustration"><b>Illustration, not a result.</b> These numbers '
            'are made up to show the layout. Real results replace them when the analysis '
            'tables are built.</div>')


def legend(items: dict[str, str]) -> None:
    st.html('<div class="cri-legend">' + " &nbsp; ".join(
        f'<span class="cri-swatch" style="background:{c}"></span>{html.escape(k)}'
        for k, c in items.items()) + "</div>")


def plot(fig, key: str | None = None, **kw):
    """st.plotly_chart with this dashboard's chrome: no mode bar clutter, our theme."""
    return st.plotly_chart(fig, key=key, theme=None, width="stretch",
                           config={"displaylogo": False, "scrollZoom": True,
                                   "modeBarButtonsToRemove": ["select2d", "lasso2d",
                                                              "toImage"]}, **kw)


def footer() -> None:
    p = provenance()
    parts = [f"Data version <b>{html.escape(p.data_version)}</b>"]
    if p.panel_to:
        parts.append(f"Panel to <b>{p.panel_to}</b>")
    parts.append(f"Last rebuilt <b>{p.last_update or 'unknown'}</b>")
    src = "contract samples (toy data)" if p.source == "sample" else "data/processed"
    parts.append(f"Source <b>{src}</b>")
    parts.append("A research stress test, not a regulatory model or investment advice")
    st.html('<div class="cri-footer">' + "".join(f"<span>{x}</span>" for x in parts)
            + "</div>")


def high_tiers() -> list[int]:
    return config.load("exposure")["high_tiers"]
