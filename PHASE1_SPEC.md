# Phase 1 spec: location-free forecasting model

Put this file in the project root, then tell Claude Code:
"Read PHASE1_SPEC.md and README.md, look through src/, then show me your plan before writing code."

---

## Goal

The product is changing. A **hospital uploads its own weekly data** (flu-like visits and total visits, the same two numbers ILINet providers report) and gets a forecast of its flu activity for the next **1–2 weeks**, then a preparation plan.

The current model is tied to **US states**: it uses the state one-hot and absolute %ILI levels. Phase 1 builds a **location-free model** that judges any location against **its own history**, so it can work for a hospital it has never seen. It also proves that this works.

**Phase 1 is only the model and its evidence.** Don't touch the app, the upload flow or the planning calculator yet. Those are Phases 2–4.

---

## 1. Disease profile (disease-agnostic structure)

Create `src/profiles.py` with a `DiseaseProfile` dataclass and one profile, `FLU`. All disease-specific choices live here, so adding RSV or dengue later means adding a profile, not rewriting code.

Fields, with flu values taken from the current `src/config.py`:
- `name` = "flu"
- `signal`: how to compute the weekly signal from raw counts: `ili_visits / total_visits * 100`
- `season_start_week` = 40
- quiet-week rule: national lab positivity share < `NONFLU_SHARE` (0.02), in runs of ≥ 2 weeks
- `excluded_periods`: the current COVID exclusions
- line parameters: `EPI_SEASONS`, `EPI_SD`, `MIN_QUIET_WEEKS`, `HIGH_SEASONS`, `HIGH_PERCENTILE`, `MIN_PEAKS`, `SAFETY_FACTOR`
- `horizons` = [1, 2]
- `context_features`: national signals (`nat_ili`, `nat_ili_diff1`, `nat_pct_pos`, `nat_pct_pos_diff1`)
- `band_names`: internal Low/Medium/High; display names "Normal / Elevated / High"

`config.py` keeps the paths. The rule constants move into or are read from the profile. The existing labelling maths must not change.

## 2. Lines for any single series

Refactor `src/labels.py` so the line computation works on **one location's weekly series**:

`compute_lines(series_df, quiet_flags, profile) -> per-season epi_thr and high_thr`

- `series_df` has date, season and signal.
- Lines for season *s* use **only seasons before s**: the same rule as now, including the fallback rules and `H = max(H, 1.25·E)`.
- When there isn't enough history, return `None` with a reason ("fewer than 3 past peaks"). Phase 2 will use this to fall back to state lines.
- The existing state pipeline must call this same function, so states and hospitals share one implementation.

## 3. Location-free features

Create `src/features_relative.py`. Let `rel = signal / epi_thr`: 1.0 means "at your own epidemic line".

| Feature | Meaning |
|---|---|
| `rel`, `rel_lag1..rel_lag4` | Level vs own epidemic line, now and last 4 weeks |
| `rel_high` = signal / high_thr | Level vs own High line |
| `rel_diff1`, `rel_diff2` | Rising or falling, in relative units |
| `pct_change1` = signal / signal_lag1 − 1 | Week-on-week growth, clipped to [−1, 3]; 0 if the lag is 0 |
| `rel_roll3_mean`, `rel_roll3_max`, `rel_roll4_std` | Recent average, max and wobble |
| `line_gap` = high_thr / epi_thr | How sharp this location's seasons usually are |
| `label_now` | Current band |
| `week_of_season`, `woy_sin`, `woy_cos` | Time of year |
| profile `context_features` | National picture |

**Not allowed:** state name or one-hot, absolute signal levels or absolute lags, or anything else that identifies the location. Targets are the same as now: band at t+1 and t+2 within the same location, using the `target_season` purge.

## 4. Experiments

All results go to `data/processed/phase1/` as CSVs, plus an auto-generated summary `reports/phase1_results.md` with the tables.

Models: persistence, seasonal naive, logistic regression, random forest and HistGradientBoosting, all class-balanced. Choose hyperparameters with the existing rolling validation, **never on the test set**. Report for h1 and h2:
- macro-F1
- per-class precision, recall and F1
- High recall
- jumps into High caught (out of total)
- false High alarms

**A. Locked test (2023-24 to 2025-26), all states.**
Compare in one table: the **current state model (GB)** against the location-free LR, RF and GB, persistence and seasonal naive. The question: *does removing location identity cost accuracy?*

**B. Leave-states-out ("new hospital" test).**
- Use `GroupKFold` by state, 5 folds, fixed seed.
- Train on the training seasons of the training states only.
- Test on the locked test seasons of the **held-out states**.
- Report the mean and SD across folds for the location-free model and for persistence on the same rows.

The question: *does it work on a location it never saw?*

**C. Small-hospital noise test.**
- A hospital sees far fewer patients than a whole state, so its %ILI is noisier.
- Write `thin_to_hospital(state_counts, weekly_total≈1000, seed)` using **binomial thinning**: draw total visits ≈ the target size, and flu-like visits ~ Binomial(total visits, state ILI share). Use the raw ILITOTAL and TOTAL PATIENTS columns.
- On the held-out states from B, rebuild lines and features from the thinned series and evaluate.
- Run it at sizes of 500, 1,000 and 3,000 visits per week.

The question: *how much does accuracy drop for a small site?*

Keep `thin_to_hospital` reusable, because Phase 2 will use it to make the clearly labelled **Demo General Hospital**.

**D. Short-history test.**
- For held-out states, compute lines using only the most recent 1, 2 or 3 seasons of the location's own history, where the rule allows it.
- Otherwise use the **state's lines** as the fallback.
- Report performance for each case.

The question: *how much history does a hospital need to upload?*

## 5. Leakage tests

Extend `tests/test_leakage.py` and keep tests A and B passing for the new features:
- **A:** tampering with future signal values doesn't change features at time t.
- **B:** deleting future seasons doesn't change lines.
- **New C:** in leave-states-out, no row from a held-out state appears in that fold's training data.
- **New D:** the location-free feature matrix contains no state identifiers and no absolute signal columns (assert against the allowed list).

## 6. Final model and files

- Train the chosen location-free model, picked by rolling validation, on all complete seasons of all states, for h1 and h2.
- Save as `models/flu/model_h1.joblib` and `models/flu/model_h2.joblib`, plus `models/flu/model_card.json`:
  - profile name
  - feature list
  - training seasons
  - the chosen hyperparameters
  - the metrics from A–D
  - known limits
- Add `python run.py phase1` (full experiments) and `python run.py phase1 --quick` (skips C and D).
- Update the README with a short section, "Location-free model".
- Keep the old state model files, but mark them as legacy in the README.

## 7. Done when

- All leakage tests pass.
- `reports/phase1_results.md` contains tables A–D and a **plain-English summary of 5 lines or fewer**: what it costs to remove location identity, whether it works on unseen locations, how noise and history length affect it, and the recommended minimum history for a hospital.
- **Report results honestly even if they're worse than hoped.** Do not tune on the test set to improve them. If the location-free model falls clearly below persistence in B, stop and tell me before going further.
- The code is commented clearly enough for me to explain it in a viva.
