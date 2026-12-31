"""Phase 5 B dashboard: data loading, map layers and figures for the Streamlit app in app/.

The Streamlit pages in app/ stay thin. Everything they show is computed here, so it can be
tested without a browser:

- `data`: reads the processed tables (or the contract samples), and says for each result
  whether it is real, not built yet, or an illustration.
- `layers`: the simplified district GeoJSON the maps draw (`python -m cri.dashboard.layers`).
- `figures`: the Plotly figures, one style for every page.
- `preview`: illustrative effects and stress rows for the two results that do not exist
  yet, so the layout can be reviewed. Every figure drawn from them carries a watermark.
"""
