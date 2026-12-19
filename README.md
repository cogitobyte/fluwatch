# 🦠 Flu Surveillance Sandbox

**Predicting next week's flu-activity band (Low / Medium / High) for every US state from CDC surveillance data, and checking honestly whether the model beats simple guessing.**

> ⚠️ **Educational surveillance prototype. Not a diagnostic tool and not a pandemic forecast.**

---

## 🎯 Project Overview

Every week the project looks at CDC flu data for **55 US states and territories** and answers one question: *will flu activity here be Low, Medium or High next week, and the week after?*

Predicting 2 weeks ahead matters because CDC publishes each week's data about a week late.

**Who it's for:** hospital planning teams. The **FluWatch** dashboard turns the forecast into an outlook, alerts and a weekly briefing.

**What makes it different:**
- 📏 **Bands, not raw numbers.** Each state gets its own "epidemic line" and "High line", built from its own past seasons.
- 🔒 **No peeking at the future.** Two automatic leakage tests check that features and thresholds use past data only.
- ⚖️ **Honest evaluation.** Every model is compared against simple baselines on seasons it has never seen, and it is scored on what matters: catching the jump into High.

---

## 🏆 Key Results

Final locked test on **2023-24 to 2025-26** (3 unseen seasons, about 8,000 state-weeks), run once with no tuning afterwards.

**1 week ahead**

| Model | Macro-F1 | High recall | Turning points caught | False High alarms |
|---|---|---|---|---|
| Persistence ("same as this week") | 0.820 | 0.720 | 0 / 137 | 137 |
| Seasonal naive ("same week last year") | 0.553 | 0.325 | 49 / 137 | 444 |
| Logistic regression | 0.832 | 0.892 | 87 / 137 | 228 |
| Random forest | 0.851 | 0.840 | 61 / 137 | 148 |
| 🏆 **Gradient boosting (deployed)** | **0.856** | **0.869** | **90 / 137** | **146** |

**2 weeks ahead**

| Model | Macro-F1 | High recall | Turning points caught | False High alarms |
|---|---|---|---|---|
| Persistence | 0.705 | 0.526 | 0 / 232 | 232 |
| 🏆 **Gradient boosting (deployed)** | **0.796** | **0.765** | **137 / 232** | **216** |

> 💡 **Key finding:** 1 week ahead, the model catches **about two-thirds of the weeks where a state jumps into High**. Copying this week's band can never catch these weeks. Two weeks ahead, it beats persistence by **+0.09 macro-F1**.

*A **turning point** is a week that is not High now but becomes High next week. Exact numbers can differ slightly between scikit-learn versions.*

---

## 🚀 Quick Start

**Requirements:** Python 3.10+

```bash
pip install -r requirements.txt

python run.py            # leakage tests -> train + evaluate + save model -> predict (about 2 min)
python run.py --quick    # same, but skips the slow season-by-season validation
python run.py predict    # weekly use: new predictions with the saved model, no retraining
python run.py test       # leakage tests only
python run.py app        # open the dashboard in your browser (no training)
```

**🔄 Weekly update:** download fresh files from the [CDC FluView portal](https://gis.cdc.gov/grasp/fluview/fluportaldashboard.html) (ILINet + ICL/NREVSS, state level, all seasons), put them in `data/raw/`, and run `python run.py predict`. Retrain once per season with `python run.py`.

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
│   ├── config.py           #   ALL settings live here
│   ├── load.py             #   1. load, clean, data-quality audit
│   ├── labels.py           #   2. epidemic line + High line -> Low/Medium/High
│   ├── features.py         #   3. leakage-safe features + 1- and 2-week targets
│   ├── models.py           #      the 3 models + scoring
│   ├── train.py            #   4. baselines, rolling validation, final test, save model
│   └── predict.py          #   5. latest alerts with probability of High + a "why" sentence
├── models/                 # model_h1.joblib, model_h2.joblib, model_card.json
├── tests/test_leakage.py   # leakage tests A and B
├── notebooks/
│   └── epidemic_research.ipynb   # research notebook: the evidence behind every design choice
├── app/                    # FluWatch Streamlit dashboard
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

- **Test A:** make the next 3 weeks 10× bigger. This week's features must not change.
- **Test B:** delete season *s* and everything after it. Season *s*'s lines must not change.

Both pass, and they run automatically with `python run.py`.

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

## 🖥️ Dashboard: FluWatch

**FluWatch** is a flu outlook and alert desk for hospital planning teams.

```bash
python run.py app        # opens at http://localhost:8501
```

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
