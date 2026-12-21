# 🦠 Flu Surveillance Sandbox

**Predicting next week's flu-activity band (Low / Medium / High) for every US state from CDC surveillance data, and checking honestly whether the model beats simple guessing.**

> ⚠️ **Educational surveillance prototype. Not a diagnostic tool and not a pandemic forecast.**

---

## 🎯 Project Overview

Every week the project looks at CDC flu data for **55 US states and territories** and answers one question: *will flu activity here be Low, Medium or High next week, and the week after?*

Predicting 2 weeks ahead matters because CDC publishes each week's data about a week late.

**Who it's for:** hospital planning teams. The **EpiTrend** app helps a hospital get ready for the next surge: it takes weekly counts of patients with symptoms, forecasts illness activity 2 weeks ahead, and estimates the staff, beds and medicines needed. Today it forecasts **flu-like illness (ILI)**, with a model trained on public US CDC flu surveillance data.

**What makes it different:**
- 📏 **Bands, not raw numbers.** Each state gets its own "epidemic line" and "High line", built from its own past seasons.
- 🔒 **No peeking at the future.** Two automatic leakage tests check that features and thresholds use past data only.
- ⚖️ **Honest evaluation.** Every model is compared against simple baselines on seasons it has never seen, and it is scored on what matters: catching the jump into High.

---

## 🏆 Key Results

> 🗂️ **Legacy state model**, except the 🏆 **hospital model** row in the 1-week table and the key finding below,
> which describe the location-free model the app uses. The other results are for the original **state model**
> (`models/model_h1.joblib`, `model_h2.joblib`), which uses the state one-hot and absolute %ILI levels.
> It is kept, and the dashboard still uses it until Phase 2. The new **location-free model** is described in
> [Location-free model](#-location-free-model-phase-1).

Final locked test on **2023-24 to 2025-26** (3 unseen seasons, about 8,000 state-weeks), run once with no tuning afterwards.

**1 week ahead**

| Model | Macro-F1 | High recall | Turning points caught | False High alarms |
|---|---|---|---|---|
| Persistence ("same as this week") | 0.820 | 0.720 | 0 / 137 | 137 |
| Seasonal naive ("same week last year") | 0.553 | 0.325 | 49 / 137 | 444 |
| Logistic regression | 0.832 | 0.892 | 87 / 137 | 228 |
| Random forest | 0.851 | 0.840 | 61 / 137 | 148 |
| 🏆 **Hospital model (gradient boosting, used by the app)** | **0.857** | **0.875** | **86 / 137** | **153** |

**2 weeks ahead**

| Model | Macro-F1 | High recall | Turning points caught | False High alarms |
|---|---|---|---|---|
| Persistence | 0.705 | 0.526 | 0 / 232 | 232 |
| 🏆 **Gradient boosting (deployed)** | **0.796** | **0.765** | **137 / 232** | **216** |

> 💡 **Key finding:** the hospital model caught **86 of 137 surges a week early (about 6 in 10)**. A surge here is a week where a state jumps into High; copying this week's band can never catch these weeks. Two weeks ahead, it beats persistence by **+0.08 macro-F1** (0.785 vs 0.705).

*A **turning point** is a week that is not High now but becomes High next week. Exact numbers can differ slightly between scikit-learn versions.*

---

## 🚀 Quick Start

**Requirements:** Python 3.10 (tested on 3.10.8). `requirements.txt` pins the exact versions the saved models
need. For screenshots, also `pip install -r requirements-dev.txt`.

**🌐 Public link:** see [DEPLOY.md](DEPLOY.md) (Streamlit Community Cloud). In cloud mode (`FLUWATCH_CLOUD=1`)
each visitor's hospitals live only in their own session's memory: nothing is written to disk.

```bash
pip install -r requirements.txt

python run.py            # leakage tests -> train + evaluate + save model -> predict (about 2 min)
python run.py --quick    # same, but skips the slow season-by-season validation
python run.py predict    # weekly use: new predictions with the saved model, no retraining
python run.py test       # leakage tests only
python run.py app        # open the dashboard in your browser (no training)
python run.py phase1     # Phase 1: location-free model + experiments A-D (10-20 min; --quick skips C and D)
```

**🔄 Weekly update:** replace the two CDC files in `data/raw/` with fresh downloads, then run
`python run.py refresh-national` (hospital forecasts) and `python run.py predict` (legacy state pages).
Exact steps: [Refreshing the country-level data](#-refreshing-the-country-level-data). Retrain once per season
with `python run.py phase1` (location-free model) and `python run.py` (legacy state model).

---

## 📁 Project Structure

```
flu-surveillance-sandbox/
├── run.py                  # one entry point for everything
├── requirements.txt
├── data/
│   ├── raw/                # CDC ILINet + ICL/NREVSS lab files (downloaded 12 Nov 2026)
│   └── processed/          # labelled data, validation results, test predictions, latest predictions
├── src/                    # the pipeline, one file per step
│   ├── config.py           #   paths + settings (the labelling rule is read from profiles.py)
│   ├── profiles.py         #   disease profiles: every flu-specific choice (Phase 1)
│   ├── load.py             #   1. load, clean, data-quality audit
│   ├── labels.py           #   2. epidemic line + High line -> Low/Medium/High
│   ├── features.py         #   3. leakage-safe features + 1- and 2-week targets
│   ├── models.py           #      the 3 models + scoring
│   ├── train.py            #   4. baselines, rolling validation, final test, save model
│   ├── predict.py          #   5. latest alerts with probability of High + a "why" sentence
│   ├── features_relative.py#   Phase 1: location-free features (signal vs own lines)
│   ├── simulate.py         #   Phase 1: thin_to_hospital (simulated hospital from state counts)
│   ├── phase1.py           #   Phase 1: experiments A-D (+ D2), report, final location-free model
│   ├── epiweek.py          #   Phase 2: Sunday-Saturday epiweeks and seasons
│   ├── national.py         #   Phase 2: country-level flu signal (bundled -> cache -> fetch)
│   ├── hospital_checks.py  #   Phase 2: upload checks (DataCheckReport)
│   ├── hospital.py         #   Phase 2: workspaces, own/provisional lines, forecast, backtest, CLI
│   ├── demo.py             #   Phase 2: demo hospitals + their backtest model (+ demo settings)
│   ├── prepare.py          #   Phase 3: Prepare page engine (settings, baseline, formulas)
│   └── storage.py          #   where workspaces live: disk (local) or the visitor's memory (cloud)
├── models/
│   ├── flu/                # location-free model (Phase 1): model_h1/h2.joblib + model_card.json,
│   │                       #   backtest_demo_h1/h2.joblib (demo backtest model, never saw the demo source)
│   └── model_h1.joblib ... # LEGACY state model (still used by the dashboard until Phase 2)
├── reports/phase1_results.md   # Phase 1 tables A-D + D2 + plain-English summary (auto-generated)
├── reports/phase2_notes.md     # Phase 2: what the demos say, known limits, surprises
├── reports/phase3_notes.md     # Phase 3: Prepare page: demo numbers, assumptions, limits
├── tests/test_leakage.py   # leakage tests A-D
├── tests/test_hospital.py  # hospital engine + UI tests H1-H15
├── tests/test_prepare.py   # Prepare page engine tests P1-P13
├── tests/test_storage.py   # local vs cloud storage tests S1-S7
├── tests/test_data_in.py   # data-in flow, Home and step bar tests D1-D10
├── DEPLOY.md               # step by step: public link on Streamlit Community Cloud
├── scripts/screenshots.py  # `python run.py screenshots`: app screenshots -> docs/screens/
├── notebooks/
│   └── epidemic_research.ipynb   # research notebook: the evidence behind every design choice
├── app/                    # EpiTrend Streamlit dashboard
└── assistant/              # knowledge assistant (next step)
```

---

## 🔬 Methodology

### 1. Data

| | |
|---|---|
| **Source** | CDC FluView: **ILINet** (% of doctor visits for influenza-like illness) + **ICL/NREVSS** (lab test positivity) |
| **Geography** | 55 locations (US states, DC, NYC, Puerto Rico, Virgin Islands…) |
| **Time range** | 2010-11 to 2026-27 (17 seasons; latest week 2026 wk 43) |
| **Frequency** | Weekly |
| **Size** | 45,468 state-weeks (1.7% missing %ILI) |
| **Modelling rows** | 33,163 (1 week ahead), from 2013-14 onwards, once every state has enough history for its lines |

A season runs from week 40 to week 39 of the next year. **2020-21 is excluded**: COVID measures removed almost all flu that season.

### 2. Labels: what counts as Low / Medium / High?

Each state gets two lines, recomputed every season from **past seasons only**:

- **Epidemic line** (CDC-style): mean + 2 SD of %ILI in *non-flu weeks* of the previous 3 usable seasons. A non-flu week has less than 2% of the season's flu-positive lab tests.
- **High line** (MEM/WHO-style): the 40th percentile of a normal curve fitted to the log of the last 5 seasons' peaks ("about as high as a typical season's peak"). It must be at least **1.25 × the epidemic line**.

```
Low  <  epidemic line  ≤  Medium  <  High line  ≤  High
```

Resulting mix: **73.8% Low · 18.7% Medium · 7.5% High.** High is rare, so the models use balanced class weights.

### 3. Features (20 + state)

| Group | Features |
|---|---|
| Recent weeks | `ili`, `ili_lag1` … `ili_lag4` |
| Rising / falling | `ili_diff1`, `ili_diff2` |
| Rolling stats | `ili_roll3_mean`, `ili_roll3_max`, `ili_roll4_std` |
| Closeness to the lines | `ratio_to_epi`, `ratio_to_high`, `label_now` |
| Time of year | `week_of_season`, `woy_sin`, `woy_cos` |
| National picture | `nat_ili`, `nat_ili_diff1`, `nat_pct_pos`, `nat_pct_pos_diff1` |
| Location | `state` (one-hot) |

Every feature uses **this week or earlier**.

### 4. Leakage tests 🔒

- **Test A:** make the next 3 weeks 10× bigger. This week's features must not change (old and location-free features).
- **Test B:** delete season *s* and everything after it. Season *s*'s lines must not change (states and a simulated hospital).
- **Test C:** in leave-states-out, no row from a held-out state is in that fold's training data.
- **Test D:** the location-free feature matrix has no state identifiers and no absolute %ILI columns.

All pass, and they run automatically with `python run.py`, `python run.py test` and `python run.py phase1`.

### 5. Evaluation strategy

```
Rolling validation ("mock exams"):  train on all seasons before s -> test on s
                                    s = 2016-17, 17-18, 18-19, 19-20, 21-22, 22-23
Final locked test:                  train on 2013-14 to 2022-23 -> test once on 2023-24 to 2025-26
Deployed model:                     retrained on all complete seasons
```

Splits are by **season and in time order**, never shuffled. Training rows whose target falls inside the test season are dropped.

**Metrics:** macro-F1 (treats all three bands fairly), High recall, turning points caught, and false High alarms.

---

## 📊 Models Tried

Average over the 6 mock-exam seasons, 1 week ahead:

| Model | Macro-F1 | High recall | Turning points caught | False alarms | Verdict |
|---|---|---|---|---|---|
| Persistence | 0.815 | 0.754 | 0 / 363 | 363 | Strong baseline, but blind to change |
| Seasonal naive | 0.521 | 0.251 | 67 / 363 | 497 | ❌ Flu seasons peak at different times each year |
| Logistic regression | 0.811 | 0.794 | **152** / 363 | 507 | Catches jumps, but raises too many false alarms |
| Random forest | 0.826 | 0.786 | 94 / 363 | 401 | Good F1, misses jumps |
| 🏆 Gradient boosting | **0.826** | 0.773 | 130 / 363 | **332** | ✅ Best balance: top F1, fewest false alarms |

**Why gradient boosting?** It ties for the best macro-F1 and raises the fewest false alarms of all five methods, and it still catches most turning points. The final locked test confirmed the choice.

---

## 💡 Key Insights

**Seasonality**
- Winter (Dec–Feb) averages **3.45% ILI**, against **0.93%** in summer (Jun–Aug): about **3.7×** higher.
- Peaks move around. The most common peak week ranged from **late November** (2022-23) and **late December** (2023-24, 2025-26) to **early February** (2016-17 to 2019-20, 2024-25) and **March** (2015-16). This is why "same week last year" works so badly.

**Seasons differ a lot**
- The share of High weeks ranges from **17.4%** (2019-20) to **0.4%** (2020-21, COVID).

**Where the model goes wrong** (final test, 1 week ahead: 146 false alerts, 61 missed)
- Most false alerts happen **at the peak**: the model expects High to continue, but the season turns down. The rest come from a rising trend that stops just below the High line.
- Most missed alerts are **sudden jumps** into High that the recent trend did not signal.
- Many errors are **borderline**: %ILI within 15% of the High line.

---

## 🧭 Location-free model (Phase 1)

**Why:** the product is moving towards a **hospital uploading its own weekly counts** (flu-like visits and total
visits). The state model can't help such a hospital, because it relies on knowing *which state* it is looking at.
The location-free model judges any location **against its own history**:

```
rel = this week's %ILI / this location's own epidemic line      (1.0 = exactly at its epidemic line)
```

- **Disease profile** (`src/profiles.py`): every flu-specific choice (signal formula, season start, quiet-week rule,
  COVID exclusions, line settings, horizons, band names). A new disease = a new profile, not new code.
- **One line function for everyone** (`compute_lines` in `src/labels.py`): states and hospitals share it.
  The refactor was checked to give **bit-for-bit identical** lines and labels to the original code.
- **21 features, none of them location-identifying:** `rel` and its 4 lags, `rel_high`, changes, growth,
  rolling stats, `line_gap`, current band, time of year and the national picture. Leakage test D checks this list.
- **Model:** gradient boosting, saved as `models/flu/model_h1.joblib`, `model_h2.joblib`
  and `models/flu/model_card.json`. **Selection rule** (rolling validation only, never the test set): among the
  families within 0.01 macro-F1 of the best (1 week ahead), pick the one catching the most jumps into High.
  The first rule (best macro-F1) picked random forest, which caught far fewer jumps on validation (94 vs 124 of 363);
  that run is kept in git history and `data/processed/phase1/archive_rf_selection/`.

| Question | Test | Answer (1 week ahead, macro-F1) |
|---|---|---|
| Does dropping location cost accuracy? | A: locked test, all states | No: **0.857** vs 0.855 for the state model (2 weeks: 0.785 vs 0.790). It caught **86 of 137 surges a week early (about 6 in 10)**, the same as the state model retrained for this test |
| Does it work on unseen locations? | B: leave-states-out, 5 folds | Yes: **0.855 ± 0.027** vs 0.816 for persistence (2 weeks: 0.769 vs 0.699) |
| What about a small hospital? | C: simulated hospitals | Accuracy drops with size: 0.815 (3,000 visits/week), 0.769 (1,000), 0.725 (500), still above persistence |
| How much history is needed? | D: 1/2/3 seasons vs full | **3 usable seasons.** With fewer, the state's lines must be used, and accuracy collapses if the hospital's %ILI level differs from its state's (0.548 at ×1.5) |

> ⚠️ Tests C and D use **simulated** hospitals (real state counts thinned to hospital size), not real hospital data.

```bash
python run.py phase1            # leakage tests + experiments A-D + final model (about 25 min)
python run.py phase1 --quick    # skips C and D
python run.py phase1 --report   # rebuild the report from saved results (seconds)
```

Full tables and the plain-English summary: **[`reports/phase1_results.md`](reports/phase1_results.md)**.
Raw results: `data/processed/phase1/`.

---

## 🏥 Hospital forecast (Phase 2)

A hospital planner enters a **hospital name** (no state or region) and uploads weekly totals. EpiTrend checks
the data, builds the hospital's **own** epidemic and High lines, forecasts the next **1–2 weeks** with the
location-free model, and shows how it **would have done** on the hospital's past seasons.
Bands are shown as **Normal / Elevated / High**.

**Upload format** (CSV or Excel; template: `data/templates/hospital_weekly_template.csv`)

| Column | Meaning |
|---|---|
| `week_start` | a date in the week (YYYY-MM-DD; DD/MM/YYYY also accepted), mapped to the Sunday–Saturday epiweek |
| `flu_like_visits` | whole number ≥ 0 |
| `total_visits` | whole number > 0 |

**Weekly totals only.** Files that look like patient-level data (several rows per week, or columns such as
name, patient, DOB, MRN, phone, address, age, sex/gender) are rejected. A constant `hospital_id`, `site_id`
or `facility_id` column is allowed and ignored.

**Data checks** (`src/hospital_checks.py`): blocking problems (unreadable dates, duplicate weeks, flu-like >
total, negative numbers, zero totals, patient-level data, fewer than 5 consecutive recent weeks) stop the
forecast, and **all** of them are reported in one pass; warnings (gaps, one-week spikes, possible incomplete
reporting, stale or future weeks) don't.
Gaps of up to 2 weeks are filled by straight-line interpolation and marked as estimated.

**Confidence levels**

| Situation | Lines | Confidence |
|---|---|---|
| 3+ usable past seasons (full rule) | the hospital's own | **High** |
| 1–2 seasons, at least 12 quiet weeks | **provisional**: epidemic line from all its quiet weeks, High line = epidemic × 2.024 (the typical High/epidemic ratio) | **Reduced** |
| Either of the above, but the country-level data is 2+ weeks older than the hospital's latest week | same | one step lower (**Reduced** or **Low**) |
| Less history | none: trend chart only, and how long until lines are possible | **Not enough history yet** |
| Blocking data problems | none | **Not enough data** |

Provisional lines were tested before use (test **D2** in `reports/phase1_results.md`): on simulated hospitals
they beat the old state-line fallback on average (+0.042 macro-F1 with 1 season), because they don't break when
a hospital's level differs from its region's. At a matching level they are slightly worse, and full own lines
beat both.

**Demo hospitals** (`data/demo/`): *Demo data, built from real public surveillance data, scaled to hospital
size. Not a real hospital.* **Demo General Hospital** (~1,000 visits/week, 4+ seasons → own lines, High
confidence) and **Demo Urgent Care** (~600 visits/week, ER-heavy, 1 season → provisional lines, Reduced).
Each is pinned to the country-level snapshot it was built with, so it behaves the same on any day and
offline. Their backtest uses a model that never saw their source data. In the app they are the two
**sample files** in Step 1 (Upload); a downloaded sample uploaded again through the drop box is a normal file.

```bash
python run.py app                                   # the app opens on Home
python run.py hospital --file my_weeks.csv --name "City General Hospital"
python run.py hospital --demo general               # or: --demo urgent
python run.py demo-data                             # rebuild the demo hospitals and their backtest model
python run.py refresh-national                      # after adding newer CDC files to data/raw/ (see below)
```

Workspaces are saved in `data/hospitals/<name>/` (not committed to git): `profile.json`, `weekly.csv`,
`uploads/` (original files with a timestamp) and `checks.json`.

### 🧰 Prepare page (Phase 3)

**Prepare** turns the forecast into what to get ready for the next 1–2 weeks: **beds, staff, medicines and
tests, vaccines**. These are **planning estimates from the hospital's own settings**: always ranges, and the
main number is always **extra vs a normal week** (the total is in small text). They are never orders.

**Normal week** (`baseline_visits`): the median flu-like visits over the hospital's Normal-band weeks in the
last 52 weeks. With fewer than 8 such weeks, it is the median of all observed weeks below the current normal
(epidemic) line, and the page says so. Estimated (gap-filled) weeks never count.

**Your numbers** (saved in `data/hospitals/<name>/settings.json`). There are **no invented defaults**. A card
whose numbers are missing shows "Add your numbers to see this". The only pre-filled value is **3 shifts a day**
(labelled, editable). The demo hospitals get example numbers marked `"demo": true`, shown with a
"Demo settings: replace with yours" pill. They are never loaded for a real workspace.

| Step | Question | Answer → stored as | Demo General | Demo Urgent Care |
|---|---|---|---|---|
| Beds | Out of 100 flu-like patients, how many do you admit? | of 100 → % | 8 | 5 |
| Beds | How many days does a flu patient usually stay? | days | 4 | 2 |
| Beds | Flu beds you can normally use | beds | 6 | 3 |
| Staff | One nurse looks after how many patients? | patients | 5 | 5 |
| Staff | Nurse shifts per day | shifts | 3 | 3 |
| Staff | How many minutes does a doctor spend per flu patient? | minutes | 15 | 12 |
| Medicines and tests | Out of 100 flu-like patients, how many get a flu test? | of 100 → % | 60 | 60 |
| Medicines and tests | Out of 100 flu-like patients, how many get antiviral medicine? | of 100 → % | 30 | 30 |
| Vaccines | How many staff do you have? | staff | 400 | 120 |
| Vaccines | How many staff are already vaccinated? | count → % of staff | 220 (55%) | 66 (55%) |
| Vaccines | Out of 100 visitors, how many are offered a flu shot? | of 100 → % | 10 | 10 |
| Vaccines | Of those 100 offered, how many say yes? | of 100 → % | 40 | 40 |
| Vaccines | Flu vaccine doses in stock | doses | 150 | 60 |

**The form** ("Your numbers") asks these as plain questions in **counts**, in four steps (Beds → Staff →
Medicines and tests → Vaccines). Each question has +/− steppers, limits and a one-line hint. Under each step,
a live preview shows that card's result for next week with the numbers as typed (for example "About 2 flu
beds in use, +1 vs a normal week · Fits"). `settings.json` keeps the same rates as before
(`PR.from_answers` / `PR.to_answers`): "8 of 100" is stored as 8%, and "220 of 400 staff vaccinated" as 55%.
So the formulas below are unchanged. **Fill with demo values** only fills the form. Saved without changes,
the numbers stay labelled "Example values: replace with yours" (in any workspace) until any value is edited.
"Add your numbers" on a card opens the same form at the first step that's missing an answer.

**Formulas** (`src/prepare.py`). They are applied to the low / likely / high flu-like visits **V** and to the
normal week **V₀**. Extra = value(V) − value(V₀), shown as "about normal" when it rounds to 0 or less:

| Number | Formula |
|---|---|
| Admissions per week | A = V × admitted% |
| Beds in use (week average) | B = A × stay days ÷ 7 |
| Bed fit | B(high) vs beds available: **Fits**, **Tight** (above 85%), or **Short by N** |
| Nurse hours per day | B × 24 ÷ patients per nurse, shown with "≈ +X shifts" (X = extra hours ÷ (24 ÷ shifts a day, to 0.1)) |
| Clinician hours per week | V × minutes per visit ÷ 60 |
| Flu test kits per week | V × tested% |
| Antiviral courses per week | V × antivirals% |
| Staff vaccine doses to go | staff × (100% − vaccinated%) |
| Patient vaccine doses per week | total visits × offered% × accepted% |
| Weeks of vaccine stock | stock ÷ (patient doses a week + staff doses to go ÷ 2) |

Vaccine numbers don't scale with the forecast. Only their urgency does: **Push vaccination now** if either
week is Elevated or High, or the outlook is rising; otherwise **Keep offering**. Numbers are calculated
unrounded and rounded only for display (whole numbers; hours to 0.5). Each card has a **How we got this**
toggle that shows the formula with the hospital's own numbers.

The page also has the prep checklist with numbers attached (shared with Forecast), the settings form, and a
**Download weekly brief** button: one self-contained HTML page with the fonts embedded, which prints to PDF.
Notes, assumptions and limits are in `reports/phase3_notes.md`.

### 🔄 Refreshing the country-level data

The hospital forecast needs the **country-level flu signal** for each week. It is built from CDC files in
`data/raw/`, which currently reach **the week ending 31 Oct 2026**. When a hospital's latest week is 2 or more
weeks newer than that, the app shows *"Country-level data ends 31 Oct 2026. Add newer CDC files to refresh."*
and lowers confidence by one step. There is no automatic download: the public API's legacy endpoints stopped
serving weeks after 22 Sept 2026 (see `reports/phase2_notes.md`). To refresh:

1. Open the **CDC FluView Interactive** portal: <https://gis.cdc.gov/grasp/fluview/fluportaldashboard.html>
   and choose **Download Data**.
2. Select both data sources, **ILINet** and **WHO/NREVSS** (clinical labs), with region type **State**, and
   **all seasons**. Download and unzip.
3. Copy these two files into `data/raw/`, **replacing** the old ones and keeping exactly these names:

   | File | What it is |
   |---|---|
   | `ILINet.csv` | weekly %ILI and visit counts per state (gives `nat_ili`) |
   | `ICL_NREVSS_Clinical_Labs.csv` | weekly clinical-lab tests and % positive per state (gives `nat_pct_pos` and the quiet weeks) |

   Keep `ICL_NREVSS_Combined_prior_to_2015_16.csv` as it is: it covers seasons before 2015-16 and doesn't change.
   If a downloaded file has a different prefix (older downloads used `WHO_NREVSS_...`), rename it to the name above.
   The files must keep CDC's layout: one title line, then the header line.
4. Run:

   ```bash
   python run.py refresh-national
   ```

   It rebuilds `data/processed/national.csv` and prints the newest week and the date it ends, e.g.
   `Country-level data rebuilt from data/raw/: 845 weeks, newest week 202649, ends 2026-12-12.`
   (The table also rebuilds automatically the next time a forecast runs, if the CDC files are newer.)
5. Optional:
   - `python run.py demo-data` rebuilds the demo hospitals on the new data. Otherwise they stay pinned to their
     snapshot, which is what you want for a presentation.
   - `python run.py predict` refreshes the legacy state pages.
   - Once per season, retrain the model with `python run.py phase1`.

### 🌏 Data origin and India path

- The model is **trained and tested on CDC ILINet (US)**, the largest open weekly influenza-like-illness
  dataset (state level, 2010–2026). This is stated on the app's *How it works* page.
- The **hospital engine is region-free**: a hospital is judged only against its own history, and no region is
  asked for or used.
- The only outside input is the **country-level flu signal** (average %ILI, lab positivity, quiet weeks), which
  currently comes from the same US data. For India, it could come from **WHO FluNet** (India, weekly lab data)
  and ILI-type syndromic reporting (**IDSP**). Swapping it means changing `src/national.py` only.
- The public US source's legacy endpoints stopped serving weeks after 22 Sept 2026, so newer country-level
  weeks come from adding fresh CDC files to `data/raw/` (see
  [Refreshing the country-level data](#-refreshing-the-country-level-data)).

---

## 🖥️ Dashboard: EpiTrend

**EpiTrend** opens on **Home**, and the hospital flow is one path in four steps (UI v4, below). The original
state-based pages described at the end of this section are **no longer reachable in the app**; their files are
kept in the repo (`app/pages/overview.py` and the others).

### UI v4: the hospital app ("pastel bento", `docs/specs/UI_SPEC_V4.md`)

```
Home --Get started--> 1 Upload --> 2 Check & learn --> 3 Forecast --> 4 Prepare
How it works: a separate page (link in the top bar)
```

- **Home** (`app/pages/home.py`): what the app does, one button (**Get started →**, to Step 1), an example and
  three facts. The example's chart and prep numbers are computed from Demo General, and the test result is read
  from `models/flu/model_card.json` (`app/home_example.py`). With a hospital already open, use the step bar on
  Step 1 to go back to its forecast.
- **Top bar**: the logo (a link to Home), the open hospital's name, a data status pill ("✓ Data OK" / "N warnings"; hover for the weeks and last
  week), and How it works.
- **Step bar** `1 Upload · 2 Check & learn · 3 Forecast · 4 Prepare`: the only navigation on the four steps.
  Steps unlock as they are reached. With too little history, Forecast and Prepare stay locked.
- **1 Upload**: two tabs.
  - *Upload a file*: a drop box (CSV or Excel) and two sample files (the demo hospitals, each with a Download
    link). A preview (weeks, date range, last 5 rows) is checked with the engine's own rules **before anything
    is saved**; blocking problems are listed and stop here. A dropped file needs a hospital name; it merges into
    an open non-demo hospital and never into a demo one (demo names are refused).
  - *Add one week*: the newest week for the open hospital (checked with the stored weeks first; a blocked week
    saves nothing). Demo hospitals can't be changed.
- **2 Check & learn**: the engine runs first, then five steps with its real numbers are revealed about 0.8 s
  apart (weeks and dates, data check, your normal and High lines with a small chart, the 21 clues, the
  forecast). Under "reduce motion", on later visits, or when the engine was slow, every step shows ticked at
  once. Ends with **See your forecast →**, or **Add more weeks →** when there is no forecast yet.
- **3 Forecast**: a bento screen. The hero shows next week's band in its colour, and the other cards show the
  chance of High in 2 weeks, the expected flu-like visits, the last 12 weeks plus the forecast, why, the report
  card (backtest), the confidence, the prep checklist and the data status.
- **4 Prepare**: beds, staff, medicines and tests, and vaccines to get ready, from the hospital's own numbers
  (see "Prepare page" above).
- **How it works**: what the lines are, what is predicted, how it was tested, where the data comes from, and
  the limits.

Opening Forecast or Prepare with no hospital (a link, a bookmark, or a refreshed page on the public link, which
starts a new session) shows one card that leads back to Step 1.

Screenshots at 1440px and 390px are in `docs/screens/`. Regenerate them with `python run.py screenshots`
(`scripts/screenshots.py`; needs `pip install playwright` and `python -m playwright install chromium` once).

Code: `app/theme.py` (colours, fonts, CSS), `app/components.py` (top bar, step bar, cards, hero, ring,
sparkline, charts, the Add one week form), `app/workspace_state.py` (open hospital + cached engine results),
`app/data_in.py` (Upload / Check & learn helpers), `app/home_example.py` (Home's example), `app/pages/home.py`, `data_in.py`, `forecast.py`,
`prepare.py`, `how_it_works.py`. Fonts (Unbounded, Outfit; OFL) are bundled in `app/static/fonts/` so the app
looks the same offline. The engine (`src/`) is unchanged by the UI.

```bash
python run.py app        # opens at http://localhost:8501
```

**Legacy pages** (the original US-state dashboard, kept in the repo but not reachable in the app):

| Page | Question it answers |
|---|---|
| Overview | What's coming in my service area, and what should we do? (KPIs, forecast strip, 52-week trend with a band forecast, actions checklist or public notice) |
| Map | Where in the country is activity building? (click a state to open it; "States to watch" list) |
| Alerts | What do we tell staff, partners and the public? Drafts are approved into a log and are **never sent** |
| Weekly briefing | What do I forward to management? (one page, download as PDF or HTML) |
| Model performance | Can we trust it? (baseline comparison, warning time, season replay with Play) |
| Settings | Service area, alert sensitivity (watch threshold 20–50%), recipient groups, workspace name (this session only) |
| About | Data, bands, model, limits, sources |

**Readiness tiers**
- 🔴 **High likely**: High is predicted next week or in 2 weeks.
- 🟠 **Medium, watch closely**: Medium is predicted, and the chance of High in 2 weeks is at or above the watch threshold (30% by default).
- 🟡 **Medium**: any other Medium forecast.
- 🟢 **Low**: Low is predicted.

The guidance contains no quantities, because there is no hospital or stock data. Sources are CDC pages, listed in `app/guidance.py`.

<details>
<summary>Dashboard notes and code map</summary>

- Use `python run.py app` rather than `streamlit run`. It loads the theme from `.streamlit/config.toml`, and on Windows it avoids a Python 3.10 bug where the server stops accepting connections.
- The app only reads `data/processed/` and `models/model_card.json`, and never trains a model. Run `python run.py predict` to refresh it.
- The maps and fonts need internet access.

Code: `app/dashboard.py` (frame: navigation, header, footer), `app/pages/*.py` (one file per page), `app/data.py` (loading), `app/state.py` (session state), `app/style.py` (colours, CSS, logo), `app/charts.py` (plotly figures), `app/report.py` (briefing), `app/guidance.py` (tiers, wording, sources).
</details>

---

## ⚠️ Known Limitations

- %ILI counts flu-like symptoms, so COVID and RSV can trigger false alerts.
- CDC revises recent weeks; training uses final revised values.
- Small territories (e.g. Virgin Islands) have very few reporting clinics.
- The 40th-percentile High line and the 1.25 safety factor are design choices (see `src/config.py`).

---

## 🔮 Future Work

- 🤖 **Knowledge assistant** (`assistant/`): answer questions about the forecast and the guidance.
- 🧪 **More signals**: state-level lab positivity, COVID/RSV data to separate flu from other viruses.
- 📉 **Fewer peak-time false alerts**: features that detect a season turning down.
- 🕒 **Real-time evaluation**: test on the first-reported (unrevised) values that are available live.

---

## 🙏 Acknowledgments

- **CDC FluView** (ILINet and ICL/NREVSS) for the public surveillance data
- **scikit-learn**, **pandas**, **Streamlit** and **Plotly**
