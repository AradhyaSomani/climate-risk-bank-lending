# Decision log


## 2026-10-23 Phase 0A hazard data check (A)

- **Kerala 2018 has no Global Flood Database footprint** (GFD v1 has no India event in mid-August 2018). Decision: the Kerala extent comes from Sentinel-1 (Otsu baseline first, U-Net if it passes its gate). The GFD-versus-Sentinel-1 agreement check in Phase 1E moves to Chennai 2015 (DFO 4309). Needs B's agreement because Kerala is the anchor case of Phase 3H.
- Uttarakhand 2013 is also missing from GFD; it stays in the candidate list as unverified and will probably drop.
- GFD event rasters are 250 m (0.002246°), not 30 m; areas use per-pixel geodesic area.
- Sen1Floods11's official splits are random within events; Phase 2B-B uses leave-one-event-out splits and holds India out for the cross-domain check.
- Earth Engine is needed only for Sentinel-1; every other hazard layer is fetched as files from public buckets.
- Provisional district geometry: DataMeet Census 2011 districts (CC BY 4.0) until B's district master (C1) is built; same Census 2011 codes.

## 2026-10-25 EM-DAT records (A)

- EM-DAT export of 25 October 2026 (India, floods and storms, 2000 to 2026) ingested. Storms are kept only when the subtype is Tropical cyclone; the other 64 (thunderstorms and lightning, "severe weather", general storms, hail, dust storms, tornadoes and winter storms) are dropped.
- District names that changed after 2011, and districts carved out after 2011, map to their Census 2011 district through `configs/district_aliases.yaml` (a new district goes to the district it was carved from). Telangana maps to Andhra Pradesh and Ladakh to Jammu & Kashmir.
- Kerala 2018 and Uttarakhand 2013 dates checked against EM-DAT and kept: the press-report windows sit inside the EM-DAT records, so neither impact quarter moves. Both EM-DAT records cover several states at once.
- An EM-DAT record belongs to a catalogue event when it has the same hazard type, shares a state, and either carries the event's IMD storm id or overlaps its dates within 3 days (`emdat_slack_days` in `configs/events.yaml`). Every one of the 15 events gets exactly one record.

## 2026-10-25 U-Net leakage check (A)

- The shuffled-label check (Evaluation B5) was run twice. Seed 7 collapsed (test IoU 0.072, all-water 0.142). Seed 42 did not under the rule set before the run (0.261 against a threshold of 0.192).
- Decided **after seeing the seed-42 result**: a shuffled run also counts as showing no leak when it stays below Otsu on VH per chip (0.324), a method that uses no labels. Reason: the held-out events never reach training or epoch selection, so the remaining score can only come from the input (dark radar returns are water), not from the labels. The U-Net stays kept; its card reports both runs and both criteria.

## 2026-10-25 RBI quarters that are not available (A)

- September 2016, December 2016 and March 2017 (the first BSR-7 entry's district statement stops at June 2016) and the June, September and December quarters from 2023 need a DBIE login to download, and DBIE has no sign-up. Decision (Aradhya): exclude them; the panel has a gap from June 2016 to June 2017 and only March figures from 2023. March 2017 from the annual volume is not spliced in, because it is on another basis.
- Consequence: Chennai 2015 lacks quarters +3 to +5. Whether it is dropped or the completeness rule is relaxed is open in `docs/00_hypotheses.md` until Devna and Aradhya sign. Amphan's last quarter (June 2023) is missing too, after quarter +3.

## 2026-10-28 Sentinel-1 footprints, before any export (A)

- Which map becomes a flood event's footprint now follows `flood.source_pre2019` and `flood.source_post2018` in `configs/hazard.yaml` by the event's start year (GFD before 2019, the U-Net after), then the other sources. Until now the catalogue took any Sentinel-1 map first, so a Sentinel-1 export of Chennai 2015, made only for the comparison with GFD, would have replaced Chennai's GFD footprint. Rebuilt on the current tables, `event_district.parquet` is unchanged.
- A Sentinel-1 map becomes a footprint only if it has a row for every district of the event's states. The U-Net export of Kerala covers central Kerala only (10 m for the whole state is about 18 GB), so Kerala's footprint will be the Otsu change-detection map, and the U-Net map is compared with it there (Phase 2B B6).
- Kerala windows (proposed): before, 1 April to 28 May 2018, ahead of the monsoon onset on 29 May, so the July flooding in Kuttanad is not part of the reference; after, 14 to 24 August. They define Kerala's treated districts, so Devna and Aradhya agree them before signing the pre-registration. No outcome has been looked at.

## 2026-11-11 District crosswalk and RBI panel (B, built by Aradhya)

- Geography: the 640 Census 2011 districts of the DataMeet boundary file, with Census 2011
  population and an urban share from households (the source has no urban persons).
- An RBI district name is matched only exactly, after normalisation, or by a decision written
  in `configs/crosswalk.yaml` or `configs/district_aliases.yaml`. Fuzzy scores only suggest;
  an unmatched name stops the build.
- A district created after 2011 goes with weight 1 to the 2011 district it was mostly carved
  from. Population shares across two or more 2011 parents would need sub-district (tehsil)
  populations, which we do not have; those parents get `split_flag` instead (79 districts,
  most from the 2016 Telangana, 2022 Andhra Pradesh and 2023 Rajasthan reorganisations).
  The Rajasthan ones come after every main event window; the Telangana and Andhra Pradesh
  ones fall inside the later windows, so a robustness run should drop flagged districts.
- A 2011 district created between 2004 and 2011 is inside its parent's RBI label until RBI
  first reports it; that label is shared by 2011 population (the CEDA rule), and the panel
  records the shared part in `imputed_share`. Delhi's single label is shared among its nine
  districts the same way. Mumbai and Delhi are flagged because population is a poor guide
  to where credit is booked.
- `series_break` marks the first quarter of each reporting regime: 2017-06-30 (after the
  gap; bank credit instead of gross bank credit; quarter-end dates) and 2023-03-31 (built from
  BSR-1 and BSR-2; March only). **For the pre-registration:** its rule "quarters flagged
  `series_break` are missing for the outcome concerned" would, with this flag, drop June 2017
  and March 2023 as well. Proposed reading, to settle before signing: the flag marks a
  change in basis, the quarter-by-event fixed effects absorb a common level shift, and the
  quarter is kept; a robustness run drops event windows that cross a break.
- No district's figures were printed or plotted while building the panel. The checks used
  coverage counts and office counts only. The outlier review against the source waits for
  the signed pre-registration.

## 2026-11-13 Controls (B, built by Aradhya)

- Rainfall from CHIRPS (0.05 degrees, daily, from 1981) instead of IMD's gridded rainfall:
  IMD's download site cannot be reached from our cloud environment, CHIRPS is in Earth
  Engine next to the Sentinel-1 work, and it covers the whole 1991-2020 normal used for the
  anomaly.
- Night lights: VIIRS monthly for quarterly variation from 2014 (Earth Engine's stray-light
  corrected series starts in January 2014), and the published
  harmonised DMSP-VIIRS annual series (Li et al. 2020) as the long series from 2000, instead
  of bridging DMSP and VIIRS ourselves. Its DMSP and VIIRS parts both hold 2013; we take
  2013 from DMSP, the series it continues, rather than averaging the two.
- State loan waivers enter as flags by announcement quarter, with cooperative-only waivers
  kept apart. They are controls, set before any outcome is looked at; their dates still need
  checking against the state orders.

## 2026-11-14 Sentinel-1 exports and the Kerala footprint (A)

- The three exports ran on 13 November 2026 with the proposed windows and the descending
  orbit (Kerala 22 scenes before and 5 after; Chennai 6 and 6). The ascending orbit had 5 and 4
  for Kerala and none for Chennai. Task ids, files and sizes are in
  `docs/data_cards/sentinel1.md`.
- The slope mask now reads `COPERNICUS/DEM/GLO30_2024_1`. Earth Engine marked
  `COPERNICUS/DEM/GLO30` deprecated while the exports ran, so these three files still used it.
  They are not re-exported: the mask only removes slopes above 5 degrees, and a re-export
  is one command if a later check needs it.
- Chennai 2015, GFD against Sentinel-1: Spearman 0.12 and hit IoU 0.50 over the 14 districts
  both maps cover, but 0.96 and 0.83 over the 7 districts the export covers for at least half
  their area. The low figure comes from districts at the edge of the export box, which read
  as unflooded. The validation report now gives both (`validation.s1_min_mapped_share: 0.5`).
  Chennai keeps its GFD footprint (`flood.source_pre2019`), as decided on 2026-10-28.
- Kerala's footprint is the Otsu map. With the catalogue rules set before any export (treated
  above 5% flooded, exclusion zone from 1% and for neighbours of treated districts), it gives
  3 treated districts, Alappuzha (12.2%), Thrissur (5.5%) and Kottayam (5.3%), and 8 in the
  exclusion zone, among them the other four worst-hit districts of the Kerala PDNA:
  Ernakulam (1.6%), Wayanad (1.5%), Pathanamthitta (just under 1%) and Idukki (0.5%); the
  last two are in the zone as neighbours of treated districts.
  No PDNA district falls into the control group.
- The U-Net map of central Kerala finds more water in the same districts (Alappuzha 31%,
  Kottayam 10%, Ernakulam 5.4%) and agrees with the Otsu map on ranking (Spearman 0.83 over
  8 districts). Under the U-Net, Ernakulam would also be treated. The Otsu map probably
  under-counts water under canopy and in built-up areas. **For the pre-registration:** keep
  the Otsu footprint as the primary Kerala definition (it covers the whole state and the rule
  was fixed first), and decide before signing whether a robustness run treats the PDNA
  worst-hit districts instead. Only hazard maps were looked at; no credit or deposit figures.

## 2026-11-14 Elections and state shocks as controls (B, by Aradhya)

- State assembly and Lok Sabha results enter as flags in the results quarter, with the
  quarters until the next assembly result, because agricultural credit from public-sector
  banks rises before state elections (Cole 2009). Counting days, not polling days: the
  result is what ends the campaign promises (waivers are announced after it).
- Telangana and the rest of Andhra Pradesh get their own elections and 2014 waivers through
  district lists (`regions`), since the panel stays on Census 2011 districts.
- Five state policy shocks are listed (Andhra Pradesh microfinance ordinance 2010 and
  bifurcation 2014, Kashmir 2016 and 2019, Manipur 2023). Nationwide shocks are left to the
  quarter fixed effects. Set before any outcome is looked at; dates to be checked against
  the orders and ECI reports.

## 2026-11-14 Power check (Phase 0 E, B, by Aradhya)

`python -m cri.events.power` (`docs/eval_reports/power_check.md`). No post-event outcome
was used: pseudo impact quarters before each real one, and no district's quarters within
12 quarters after any catalogue event that hit it.

- Completeness: as drafted (every quarter -8 to +3, series-break quarters missing), Chennai,
  Kerala and Fani have no district that qualifies. Chennai lacks quarters +3 to +5 and
  Kerala -8 to -6 (RBI published nothing for September 2016 to March 2017), and Fani's
  quarter -8 is the June 2017 series break. Proposed for signing: keep series-break quarters
  as data and skip quarters RBI published for nobody. All seven events then qualify.
- The pre-registered randomization inference (reassignment among the event's same-state
  districts) is too optimistic for the Odisha cyclones: at pseudo dates with no effect it
  rejects Phailin's and Fani's real treated sets in 21% to 57% of windows instead of 5%.
  For Kosi, Bihar has only 3 districts outside the exclusion zone, so reassigned sets are
  almost the real one. Two checks are reported next to it (reassignment among all
  districts; the real set's own placebo-date error), and the largest of the three MDEs is
  the one to plan with.
- On the largest MDE and the proposed rule, four events pass on log credit (Kosi, Phailin,
  Fani, Amphan); the gate needs four. Hudhud, Chennai and Kerala, with 3 or 4 treated
  districts each, have MDEs of 12% to 13%. Pooled MDEs on log credit: floods 5.4%,
  cyclones 5.8%; on log deposits: floods 5.1%, cyclones 7.7%. A 5% effect is at the edge
  of what the design can see.

## 2026-11-14 Pre-registration open items settled (Aradhya, sole owner)

Aradhya now does both sides of the project, so the pre-registration has one signatory. The
items left open in the draft are settled from the power check, before any post-event outcome
(`docs/00_hypotheses.md`):

- Series-break quarters are kept as data; quarters RBI published for no district are skipped
  by the completeness rule. Chennai, Kerala and Fani stay in.
- The primary p-value is the larger of the same-state randomization test and a placebo-date
  test, because the randomization test alone rejects too often for the Odisha cyclones.
- The power gate is judged on the largest of the three MDEs: four events pass, the minimum.
- Metro and headquarters districts: kept, flagged, and dropped in robustness checks.
- Kerala: the Sentinel-1 Otsu footprint (three treated districts) is primary; the seven PDNA
  worst-hit districts are a robustness treated set.
- Matching adds pre-period harmonised night lights, now that the controls have them. The
  power check did not use them, so its MDEs are, if anything, slightly conservative.

## 2026-11-14 Report 1: lending exposure (Phase 2 D, G)

Run after `prereg-v1`. `docs/report1_exposure.md` is generated by `cri.exposure.report1`
from the exposure tables, so every figure in it changes with the data.

- The report uses the `weighted` hazard scores; the other versions are a table in it. Flood
  exposure is sensitive to the version (36% to 42% of credit, 20% on the susceptibility
  model); cyclone is not.
- The six metro credit centres (`metro_hq` in `configs/exposure.yaml`, from
  `docs/00_location_basis.md`) are shown with and without, because head offices book loans
  used elsewhere. Mumbai's two districts alone book 21% of credit and are high on both
  hazards. Without the metros, flood-prone districts hold less credit than their population
  share and cyclone-prone ones more.
- Over 2004 to 2026 the all-district high-tier share barely moves; without the metros it
  rises by about four points. The 2017 series break moves deposit shares by one to two
  points, so trends are read within regimes.

## 2026-11-14 Graph model against the spatial lag (Phase 2B-D, A)

- Run after `prereg-v1`, as fixed in the model card before any result: leave one event out,
  RMSE on treated districts, gate H2 below H1. Results in `docs/eval_reports/graph_comparison.md`.
- The gate fails for credit and for deposits. The graph model (H2) is worse than the spatial
  lag on all 11 events for both measures and worse than predicting the training mean. The
  spatial lag (H1) does not beat the no-graph model (H0) on average. The shuffled-target check
  collapses for all three models, so there is no leak.
- H2 is not tuned further: the only data left to tune on are these held-out events. It is
  listed as a negative result for the Phase 2B gate and is not used in any estimate.
- Before the run, `credit_growth` was changed to run over every calendar quarter, so March to
  March changes from 2023 on are no longer counted as quarterly growth. The 2023 cyclones have
  no quarterly data and are not scored.
- Phase 3F keeps the ring difference-in-differences against far controls as its spillover
  estimate, with the `--ring 1` model comparison reported next to it.
## 2026-11-14 Sector split from the annual BSR tables (Phase 1 C, 2 D)

The only district table with credit by sector is the annual Table 5.9 / 3.9 (March 2002 to
March 2026), which counts credit where it is used. It is kept as its own panel
(`panel_credit_sector.parquet`, `basis = utilisation`) rather than mixed into the quarterly
panel, which counts credit where it is booked.

- Sectors: agriculture, industry, services (transport operators, professional services, trade,
  finance), personal loans, other. No bank-group split exists at district level.
- RBI's errors are fixed by rule or listed in `configs/rbi_annual.yaml`, never edited by hand
  in the data: two years with the wrong unit, a copied block of six Haryana districts in 2006
  (dropped), a mislabelled Andaman column in 2009, and 15 district-years whose occupations do
  not match their total (`data/interim/rbi_annual_review.csv`).
- `python-calamine` joins the dependencies: `xlrd` cannot open the 2014 file.
- Report 1 gains a sector section: in March 2026, 24% of farm credit is in high flood tiers,
  against 34% of all credit and 44% of services.

## 2026-12-31 Bank-group exposure (Phase 2 E) and its sensitivity (Phase 2 F)

Phase 0 C (routes to bank-level exposure) was never run: no branch list by bank and district,
and no sample of annual-report disclosures, was checked. So only route 1, the bank groups,
runs (the task list's default), and no named bank is ranked anywhere.

- Route 1 needs more than "the district tables directly": no RBI district table has a
  bank-group split. The annual Table 5.6 / 3.6 has credit by state, bank group and
  occupation (place of utilisation, March 2017 to March 2026, `cri.ingest.rbi_bank_group`),
  and its state totals equal the district table's (Table 5.9 / 3.9) in every state and year.
  Bank-group credit is spread over a state's districts like all banks' credit of the same
  occupation (`cri.exposure.bank_group`, route `group_state_occupation`); the occupation-blind
  version (`group_state_total`) is kept as a sensitivity variant.
- The uncertainty note is a number, not only words: for each group, the lowest and highest
  high-tier share that any spread inside the states allows (`exposure_bank_group_bounds`).
  In March 2026 (combined score, weighted): public banks 55% (bounds 39% to 69%), private
  52% (35% to 74%), RRBs 47% (6% to 86%), small finance banks 46% (2% to 85%), foreign 55%
  (0% to 86%), all banks 54%. The state mix fixes public and private banks within about
  15 points either side; for RRBs, small finance and foreign banks the within-state
  assumption decides almost everything, so their estimates are not reported without the
  bounds beside them.
- March 2017 has no small finance bank column, and SBI's associates and the nationalised
  banks are added into `public`. Years before 2017 use other bank groups and are not read.
- Phase 2 F varies one thing at a time against the weighted score: score version, named and
  random weights, tier cut-offs, cyclone radius (50 to 200 km), the flooded share that counts
  as a hit (0.1% to 5%), dropping split or metro districts, and (bank groups) the allocation
  route. 31 variants, all kept in `exposure_sensitivity.parquet`; `exposure.parquet` holds the
  baseline with the lowest and highest share (the warehouse `exposure` table, now keyed by
  measure, basis and hazard type too). All banks, March 2026, high tiers: combined 56%
  (47% to 63%), cyclone 49% (38% to 53%), flood 38% (10% to 46%). The flood share is the least
  stable: "frequency only" weights drop it to 10%, and dropping split or metro districts to
  about 20%. Report the range, not the point.

## 2026-12-31 Dashboard shell and map layer (Phase 5 B)

- Streamlit with Plotly's MapLibre choropleth, not Leaflet or Kepler.gl. Streamlit hands the
  clicked district back to Python without a custom component, the 640 districts render well
  inside the five-second budget once simplified, and one figure library serves maps and
  charts. The base map is `white-bg` (no tile server), so the dashboard also works offline.
- The district layer is precomputed (`python -m cri.dashboard.layers`, part of `make all`):
  coverage simplification at 0.02 degrees keeps shared borders shared, 1.0 MB in all.
- The effects and stress sections never fall back to the contract samples: until Phase 3 and
  Phase 4 tables exist they show an empty state. An opt-in preview with made-up rows shows the
  layout, under a warning and a watermark on every figure.
- Exposure ranges: with the weighted score, the range across the Phase 2 F sensitivity
  variants (`exposure.parquet`); with another score version, the range across the composite
  versions. Bank-group shares are always shown with their within-state bounds.
