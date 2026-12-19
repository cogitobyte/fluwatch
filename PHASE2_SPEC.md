# Phase 2 spec: hospital engine (upload → check → own lines → 2-week forecast)

Put this file in the project root, then tell Claude Code:
"Read PHASE2_SPEC.md, reports/phase1_results.md and src/, then show me your plan before writing code."

---

## Goal

A hospital planner sets up a workspace (**hospital name only, no state or region**) and uploads weekly totals. FluWatch then:
1. checks the data
2. builds the hospital's **own** epidemic and High lines
3. forecasts the next **1–2 weeks** with the Phase 1 location-free gradient boosting model
4. shows how FluWatch **would have done** on the hospital's own past seasons

Phase 2 = the engine, its tests, demo data and **one basic screen** to see it working. The preparation plan (Phase 3) and the full app redesign (Phase 4) come later. Don't start them.

Display names for the bands everywhere in hospital outputs: **Normal / Elevated / High** (internally still Low / Medium / High).

**Presentation rule: no US state names anywhere in the hospital flow, UI, demo names or messages.** The project is presented in India. The national US signal is labelled **"country-level flu signal"** in the UI. The fact that the model is trained on CDC ILINet (US) data is stated honestly on the About / "How it works" page and in the README, but it isn't part of the hospital flow.

---

## 1. Upload format

- Columns: `week_start` (date), `flu_like_visits` (int ≥ 0), `total_visits` (int > 0).
- Accept CSV and Excel (.xlsx). Provide a downloadable template: `data/templates/hospital_weekly_template.csv`, with a header and 3 example rows.
- Map each `week_start` to the profile's epiweek and season (same rule as ILINet: week runs Sun–Sat, season starts at week 40).
- Weekly **totals only**. Reject any file that looks like patient-level data:
  - more than one row per week before aggregation, or
  - extra columns whose names suggest personal data (name, patient, id, dob, age, sex, address, phone, mrn)

  Show a clear message explaining that FluWatch only accepts weekly totals.

## 2. Hospital workspace (saved)

- `data/hospitals/<slug>/`:
  - `profile.json`: name, created date
  - `weekly.csv`: the cleaned series
  - `uploads/`: original files with a timestamp
  - `checks.json`: the latest data-check report
- **Add one week:** append a single week (form or small file). It is re-validated and the forecast re-runs.
- Re-uploading overlapping weeks: the new values replace the old ones, and this is listed in the check report.

## 3. Data checks (`src/hospital_checks.py`)

A `DataCheckReport` with `blocking` and `warnings` lists. Each item has a code, a plain-English message and the affected weeks.

**Block:**
- unreadable dates
- duplicate weeks
- flu-like visits > total visits
- negative numbers
- total visits = 0
- patient-level data (see section 1)
- fewer than 5 consecutive recent weeks

**Warn:**
- missing weeks: fill gaps of ≤2 weeks by linear interpolation of %ILI on total visits, and mark those weeks as `imputed`. Report longer gaps and don't fill them.
- one-week spike or drop: %ILI change more than 3× the series' typical weekly change
- possible incomplete reporting: total visits below 50% of the trailing 8-week median
- latest week more than 2 weeks before the latest national data week (stale)
- future dates

## 4. Lines and confidence (region-free)

Use `compute_lines(series, quiet_flags, FLU)` from Phase 1 with the **country-level** quiet-week flags aligned by week. **No state data is used for a hospital.**

| Situation | Lines used | Confidence label |
|---|---|---|
| Own lines available for the forecast season (full rule) | Hospital's own | **High** |
| Not enough for the full rule, but ≥ 1 season of the hospital's own data with ≥ 12 quiet weeks | **Provisional own lines** (below) | **Reduced** |
| Less than that | none | **Not enough history yet** (no band forecast; show the trend chart and say how many more weeks are needed) |
| Data blocked or < 5 recent weeks | none | **Not enough data** (no forecast) |

**Provisional own lines:**
- **Epidemic line E** = mean + 2·SD of %ILI over **all** of the hospital's available quiet weeks from earlier seasons (same quiet-week definition and exclusions; the minimum is relaxed from 20 to 12 weeks).
- **High line H** = E × **typical line gap**, where the typical gap is the median of `high_thr / epi_thr` across all states and seasons in the training data. Save this constant in `models/flu/model_card.json` and the FLU profile. H must be at least 1.25·E. Keep it simple: don't mix in the hospital's 1–2 own peaks (too few to trust), but show them on the chart for reference.
- Show it to the user plainly: "You have 1 season of data, so these lines are estimated. They'll firm up after 3 seasons."

**Test it before relying on it (D2).** Extend Phase 1 test D on thinned hospitals:
- 1 and 2 seasons of history, levels ×0.7 / ×1.0 / ×1.5, h1 and h2
- compare **provisional own lines** against the old **plain state-line fallback** (for reference only), and against full own lines
- add the results to `reports/phase1_results.md` as D2, with a one-line verdict

If provisional lines are clearly worse than the state-line reference on average, report it and stop. Don't add the state fallback back into the product without asking me.

## 5. Country-level context data (`src/national.py`)

The model needs `nat_ili`, `nat_ili_diff1`, `nat_pct_pos`, `nat_pct_pos_diff1` and the quiet-week flags for every hospital week.

`get_national(weeks)`:
1. Use the bundled processed national data.
2. If weeks are missing (the hospital is newer than our data), **fetch** from CMU Delphi Epidata:
   - ILINet: `https://api.delphi.cmu.edu/epidata/fluview/?regions=nat&epiweeks=YYYYWW-YYYYWW` (fields `ili`, `num_ili`, `num_patients`)
   - Clinical labs: `https://api.delphi.cmu.edu/epidata/fluview_clinical/?regions=nat&epiweeks=...` (fields `total_specimens`, `total_a`, `total_b`, `percent_positive`)
   - Docs: https://cmu-delphi.github.io/delphi-epidata/api/fluview and https://cmu-delphi.github.io/delphi-epidata/api/fluview_clinical.html
   - Both are documented as **legacy endpoints being phased out** (V5 replacements: `fluview_ilinet`, `fluview_resp_lab_clinical`). Keep all fetching inside this one module, with the base URL in config, so it can be swapped.
3. Cache fetched rows in `data/raw/national_cache.csv`.
4. If the fetch fails or is rate-limited, use the last available week, add the warning "National data is N weeks old" and lower the confidence label by one step.

**Consistency check (test):** on weeks we already have, fetched values must match bundled values closely: %ILI within 0.05, and `nat_pct_pos` computed the **same way** as `load_national_lab`. If the definitions differ, document the difference and use our definition. The test is skipped when offline.

## 6. Forecast output (`src/hospital.py`)

`forecast_hospital(workspace) -> HospitalForecast` with:
- the latest week, its %ILI, current band and lines used (own or provisional), plus the confidence label and the reason
- for **h1 and h2**: band probabilities and the most likely band
- **Expected flu-like visits range** for each horizon:
  - %ILI interval of the most likely band, using that week's lines: Normal [0, E), Elevated [E, H), High [H, the hospital's highest past peak, or 1.5·H if none]
  - multiply by expected total visits (median of the last 4 weeks), rounded
  - also show the probability-weighted midpoint
- a short **"why" sentence** in plain words, built from the features (e.g. "Flu-like share has risen 3 weeks in a row and is 85% of the way to your High line.")

Model: the Phase 1 final location-free model from `models/flu/` (selected by the jumps-caught rule).

## 7. Backtest: "how would FluWatch have done for you?"

`backtest_hospital(workspace)`:
- For every past week where lines exist, forecast h1 and h2 using **only data up to that week**. Features are causal, and lines come from earlier seasons.
- Compare with what actually happened.
- Output: weeks right / total, **rises into Elevated or High caught early** ("warned 1 week early on 4 of 5 rises"), false alarms, and a per-week table for a timeline strip.

**Important for honesty:** the demo hospitals are made from real regional data. Their backtest must use a model **trained without their source region** (reuse or retrain the Phase 1 leave-states-out logic). Otherwise the model has already seen that region's history. Label it in the UI without naming the region: "Backtest uses a model that never saw this hospital's source data."

## 8. Demo hospitals (`src/simulate.py`, `data/demo/`)

Use `thin_to_hospital` with a fixed seed:
- **`demo_general_hospital.csv`:** "Demo General Hospital", about 1,000 visits per week, from season 2022-23 to the latest week (4+ seasons). Built from one real ILINet region's counts. Expected path: own lines, **High** confidence.
- **`demo_urgent_care.csv`:** "Demo Urgent Care", about 600 visits per week, flu-like share × 1.4 (an ER-heavy site), **only the last season + the current one**. Expected path: provisional lines, **Reduced** confidence.
- Source region: West Virginia for both (internal only). Record it in `data/demo/README.md` and in code, **never in the UI**.
- `data/demo/README.md` says: "Demo data, built from real CDC ILINet regional data, scaled to hospital size. Not a real hospital." The UI shows: "Demo data, built from real public surveillance data, scaled to hospital size." 
- `python run.py demo-data` regenerates them.

## 9. Basic screen

Add **one** Streamlit page, `app/pages/hospital.py` ("Hospital forecast"), that's simple and functional. The polished design comes in Phase 4.
1. Setup: hospital name, or **"Load demo hospital"** (a choice of the two demos).
2. Upload, or add one week.
3. **Data check report:** blocking items in red, warnings in amber. No forecast if anything blocks.
4. **Forecast card:** next week and in 2 weeks (band, chance, expected flu-like visits range), confidence label with its reason, and the why sentence.
5. **Chart:** the hospital's weekly %ILI with its lines (own or provisional, labelled), imputed weeks as hollow points, and the 2 forecast weeks shaded.
6. **Backtest summary:** the headline sentence and a small timeline strip.

## 10. Tests

- `tests/test_hospital.py`:
  - each blocking rule triggers on a crafted bad file
  - the patient-level file is rejected
  - gap filling only fills gaps of ≤2 weeks
  - provisional lines: with 1 season, E matches a hand calculation, and H = E × gap (≥ 1.25·E)
  - no state or region name appears in any hospital output, message or demo display name (search the UI strings)
- **Causality test:** changing hospital values after week t doesn't change the forecast made at week t, or the backtest row for week t.
- **Backtest leakage test:** the demo backtest model's training rows contain no rows from the demo's source state.
- National consistency test, skipped when offline.
- All Phase 1 tests still pass.

## 11. Commands and docs

- `python run.py hospital --file <csv> [--name "..."]` prints the check report, forecast and backtest headline.
- `python run.py demo-data` regenerates the demo files.
- README: a "Hospital forecast" section with the upload format, confidence levels, the demo-data note and the commands. Add a short "Data origin and India path" note: trained and tested on CDC ILINet (US), the largest open weekly ILI dataset; the hospital engine is region-free; for India, the country-level signal could come from WHO FluNet (India, weekly) and ILI-type syndromic reporting (IDSP).
- Commit at the end, in logical steps (engine, demo data, screen).

## 12. Done when

- All tests pass, and both demo hospitals run end-to-end in the app and in the CLI.
- Demo General shows **High** confidence; Demo Urgent Care shows **Reduced**, with the provisional-lines note.
- The D2 provisional-lines result is in the report, with a one-line verdict.
- A short `reports/phase2_notes.md`:
  - what each demo hospital's forecast and backtest say
  - known limits: simulated hospitals; country-level (US) signal and quiet weeks applied to every hospital, so a real Indian deployment needs Indian national data; legacy API endpoints
  - anything that surprised you
- **Report honestly. Don't tune on test or backtest results.** If the provisional lines or the backtest look bad, say so and stop.
