# Dashboard (Phase 5 B)

A Streamlit app over the processed tables: `app/streamlit_app.py`, with one script per page in
`app/views/` and everything it computes in `src/cri/dashboard/` (tested without a browser in
`tests/dashboard/`).

```bash
make install-pinned        # streamlit and plotly are in the lock files (extra `dashboard`)
make dashboard-data        # the simplified district layer (also part of `make all`)
make dashboard             # http://localhost:8501, on data/processed
make dashboard-sample      # on the contract samples, no data needed (toy districts)
```

## Pages

| Page | What it shows | Reads |
| --- | --- | --- |
| Overview | The three results (exposure, effects, stress) and whether each is built | all |
| Hazard map | Flood, cyclone and combined tier per district under each score version; click or search a district for its tiers under every version, its indicators, the catalogue events that hit it and its EM-DAT records | `hazard_scores`, `hazard_indicators`, `events`, `event_district`, `disaster_records` |
| Exposure | Share of credit or deposits by tier, the high-tier share since 2004, the sector split, bank groups with their bounds, and the districts that carry it; optional view without the six metro credit centres | `panel_credit_deposit`, `hazard_scores`, `exposure`, `exposure_by_sector`, `exposure_bank_group_bounds` |
| Event explorer | One event: heavily treated, treated, excluded and candidate control districts on the map, then the event-study path and headline window with the pre-trend test and the checks | `events`, `event_district`, `effects`, `effects_path` |
| Stress test | One scenario's footprint (hypothetical ones say so on the map), the lending inside it, then the change by bank group and horizon with its interval and the variance split | `scenarios`, `scenario_district`, `stress_results` |
| Method | What each number is and is not, the rules and config files, data versions, negative results of Phase 2B and the known data limits | configs, all tables, `model_runs` |

## Design rules (task list, Phase 5 B) and how they are kept

- **Intervals always shown.** Every exposure share carries its range: across the 30 sensitivity
  variants of Phase 2 F with the weighted score, across the three composite score versions
  otherwise. Bank-group shares always sit beside their within-state bounds. Event-study and
  stress figures draw no estimate without its interval, and the stress page drops any row
  whose median, lower or upper bound is missing (the same rule as the API).
- **No loss numbers.** The pages show shares, amounts outstanding and changes in credit and
  deposits; nothing is called or computed as a loss. The caveat that credit is not defaults and
  booking location is not borrower location is on every result page.
- **Hypothetical scenarios are labelled on the map itself** (`figures.footprint_map`).
- **Data version and last update in the footer** of every page: the tables' `data_version`,
  the last panel quarter, and the later of the last run-log step and the newest table.
- **Results that are not built are not faked.** Until `effects.parquet` and
  `stress_results.parquet` exist, those sections show an empty state; the contract samples
  are never used for them. A reader can switch on a preview of the layout drawn from made-up
  rows (`cri.dashboard.preview`): a warning sits above it and every figure carries an
  "ILLUSTRATION · NOT A RESULT" watermark.
- **Opens in under five seconds.** Maps draw a precomputed, coverage-simplified GeoJSON
  (`python -m cri.dashboard.layers`, 1.0 MB for 640 districts) on a tile-free map, and the
  tables are read once and cached. Measured on a cold server (Chromium, 1440 px): Overview
  1.5 s, Hazard map 2.2 s, Exposure 1.6 s, Event explorer 2.2 s, Stress test 1.4 s.

## Map layer choice

Plotly's MapLibre choropleth (`go.Choroplethmap`) inside Streamlit, chosen over Leaflet
(`streamlit-folium`) and Kepler.gl: it needs no extra component, Streamlit returns the clicked
district to Python natively (`on_select`), it renders the 640 districts well inside the time
budget, and the same figure code draws the charts. The base style is `white-bg`, so the
dashboard needs no tile server and works offline. See `docs/decision_log.md` (2026-12-31).

## When the analysis tables land

- Phase 3 writes `effects.parquet` (C5) and `effects_path.parquet` (one row per event quarter).
  The event explorer then plots the path of the `main` specification for the chosen outcome and
  estimator, the headline window (`primary` rows), the pre-trend p-value and every other
  specification (placebos, leave-one-event-out) in a table beside it.
- Phase 4 writes `stress_results.parquet` (C5). The stress page then shows medians and intervals
  by bank group and horizon, and the variance split.
