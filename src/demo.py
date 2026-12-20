"""Demo hospitals: clearly labelled, made from real public surveillance data scaled to hospital size.

    python run.py demo-data     rebuilds everything below (fixed seeds, so the result is reproducible)

  data/demo/demo_general_hospital.csv     "Demo General Hospital": ~1,000 visits/week, 2022-23 to the latest week
                                          -> 4+ seasons, so it gets its OWN lines (High confidence)
  data/demo/demo_urgent_care.csv          "Demo Urgent Care": ~600 visits/week, flu-like share x1.4 (ER-heavy),
                                          only the last season + the current one -> PROVISIONAL lines (Reduced)
  data/demo/<demo>_national.csv           the country-level snapshot each demo was built with. A demo is PINNED
                                          to it, so its confidence never depends on today's date or the internet.
  models/flu/backtest_demo_h1/h2.joblib   the model the demos' backtest uses: trained WITHOUT the source region
                                          (and only on seasons before the backtest seasons)

The source region is recorded HERE and in data/demo/README.md only. It must never appear in the app.
"""
import json
from datetime import date

import joblib
import pandas as pd

from . import config as C
from . import national as N
from .epiweek import epiweek, season_of, week_start
from .load import load_ili
from .profiles import FLU
from .simulate import thin_to_hospital

DEMO_SOURCE = "West Virginia"        # internal only: never shown in the UI
DEMO_UI_NOTE = "Demo data, built from real public surveillance data, scaled to hospital size."
DEMOS = {
    "general": {"name": "Demo General Hospital", "file": "demo_general_hospital.csv", "weekly_total": 1000,
                "share_scale": 1.0, "first_season": "2022-23", "seed": 2022},
    "urgent": {"name": "Demo Urgent Care", "file": "demo_urgent_care.csv", "weekly_total": 600,
               "share_scale": 1.4, "first_season": "2025-26", "seed": 2025},
}
# Example Prepare-page settings for the demo hospitals ONLY (saved with "demo": true; src/prepare.py never loads
# them for a non-demo workspace). Plausible, round numbers; the page shows "Demo settings: replace with yours".
DEMO_SETTINGS = {
    "general": {"admit_pct": 8, "stay_days": 4, "beds_available": 6, "patients_per_nurse": 5, "shifts_per_day": 3,
                "minutes_per_visit": 15, "tested_pct": 60, "antiviral_pct": 30, "staff_total": 400,
                "staff_vaccinated_pct": 55, "offered_pct": 10, "accept_pct": 40, "doses_in_stock": 150},
    "urgent": {"admit_pct": 5, "stay_days": 2, "beds_available": 3, "patients_per_nurse": 5, "shifts_per_day": 3,
               "minutes_per_visit": 12, "tested_pct": 60, "antiviral_pct": 30, "staff_total": 120,
               "staff_vaccinated_pct": 55, "offered_pct": 10, "accept_pct": 40, "doses_in_stock": 60},
}

README = """# Demo hospitals

Demo data, built from real CDC ILINet regional data, scaled to hospital size. Not a real hospital.

| File | Display name | Size | Flu-like share | History |
|---|---|---|---|---|
| `demo_general_hospital.csv` | Demo General Hospital | ~1,000 visits/week | same as source | {g_from} to {last} |
| `demo_urgent_care.csv` | Demo Urgent Care | ~600 visits/week | source x 1.4 (ER-heavy) | {u_from} to {last} |

- **Source region (internal only, never shown in the app):** {source} (CDC ILINet state-level counts).
- **Method:** binomial thinning (`src/simulate.py: thin_to_hospital`): weekly total visits ~ Poisson(size),
  flu-like visits ~ Binomial(total visits, source flu-like share x scale). Fixed seeds: {seeds}.
- **Country-level snapshot:** each demo is pinned to `<demo>_national.csv`, the country-level data it was built
  with (latest week {last}), so the demo's confidence doesn't depend on the date or on internet access.
- **Backtest model:** `models/flu/backtest_demo_h1/h2.joblib`, trained without the source region and only on
  seasons before 2023-24, so the demo backtest never uses a model that saw this data.
- Rebuild: `python run.py demo-data` (built {built}).
"""


def source_counts():
    """The source region's weekly ILINet counts: the bundled CDC file, plus newer weeks from the fetch cache."""
    d = load_ili()
    s = d[d["state"] == DEMO_SOURCE][["year", "week", "ili_visits", "patients"]]
    newer = N.cached_location_counts(DEMO_SOURCE)
    newer = newer[(newer["year"] * 100 + newer["week"]) > (s["year"] * 100 + s["week"]).max()]
    if len(newer):
        s = pd.concat([s, newer])
    s = s.dropna().astype({"year": int, "week": int})
    s["season"] = [season_of(y, w) for y, w in zip(s["year"], s["week"])]
    return s.sort_values(["year", "week"]).reset_index(drop=True)


def build_demo_data(allow_fetch=True):
    """Write the two demo CSVs, their country-level snapshots and data/demo/README.md."""
    C.DEMO_DIR.mkdir(parents=True, exist_ok=True)
    y, w = epiweek(date.today())
    nat = N.get_national(upto_yw=y * 100 + w, allow_fetch=allow_fetch)    # may add newer weeks to the cache
    src = source_counts()
    last_yw = min(int((src["year"] * 100 + src["week"]).max()), nat.latest_yw)   # both must cover the last week
    src = src[(src["year"] * 100 + src["week"]) <= last_yw]
    snapshot = nat.table[nat.table["yw"] <= last_yw][N.TABLE_COLS]
    for key, d in DEMOS.items():
        rows = src[src["season"] >= d["first_season"]]
        h = thin_to_hospital(rows, d["weekly_total"], seed=d["seed"], share_scale=d["share_scale"])
        out = pd.DataFrame({"week_start": [week_start(a, b).isoformat() for a, b in zip(h["year"], h["week"])],
                            "flu_like_visits": h["hosp_ili_visits"].astype(int),
                            "total_visits": h["hosp_total"].astype(int)})
        out.to_csv(C.DEMO_DIR / d["file"], index=False)
        snapshot.to_csv(C.DEMO_DIR / d["file"].replace(".csv", "_national.csv"), index=False)
    last = week_start(last_yw // 100, last_yw % 100).isoformat()
    (C.DEMO_DIR / "README.md").write_text(README.format(
        g_from=DEMOS["general"]["first_season"], u_from=DEMOS["urgent"]["first_season"], last=last,
        source=DEMO_SOURCE, seeds=", ".join(f"{d['name']} {d['seed']}" for d in DEMOS.values()),
        built=date.today().isoformat()), encoding="utf-8")
    return last, nat.notes


# ---------------------------------------------------------------- backtest model

def demo_backtest_training_rows(h):
    """The rows the demo backtest model is trained on: Phase 1's leave-states-out training rows for the fold
    that holds out the source region (no source-region rows; only seasons before 2023-24)."""
    from . import phase1 as P1
    _, _, frame = P1.build_state_frame()
    data, _ = P1.modelling_rows(frame)
    folds = P1.state_folds(data["state"].unique())
    k = next(i for i, f in enumerate(folds) if DEMO_SOURCE in f)
    train, _ = P1.fold_split(data, h, folds[k])
    return train, k, len(folds[k])


def train_demo_backtest_model():
    from . import phase1 as P1
    card = json.loads((C.MODEL_DIR / FLU.name / "model_card.json").read_text())
    info = {"purpose": "Backtest model for the demo hospitals only. Trained without the demo's source region "
                       "and only on seasons before the backtest seasons.",
            "model": card["model"], "hyperparameters": card["hyperparameters"], "training": {}}
    for h in FLU.horizons:
        train, k, n_out = demo_backtest_training_rows(h)
        m = P1.make_lf_model(card["model"], card["hyperparameters"][f"h{h}"]).fit(train[P1.FEATS], train[f"target_h{h}"])
        joblib.dump(m, C.MODEL_DIR / FLU.name / f"backtest_demo_h{h}.joblib")
        info["training"][f"h{h}"] = {"rows": int(len(train)), "locations": int(train["state"].nunique()),
                                     "seasons": f"{train['season'].min()} to {train['season'].max()}",
                                     "phase1_fold": k, "held_out_locations": n_out}
    (C.MODEL_DIR / FLU.name / "backtest_demo_card.json").write_text(json.dumps(info, indent=2))
    return info


# ---------------------------------------------------------------- loading a demo into a workspace

def load_demo(key, root=None, store=None):
    """A fresh workspace for a demo hospital (any earlier copy is replaced), pinned to its snapshot.
    data/demo/ is only READ: the workspace copy goes into `store` (data/hospitals/ by default, or a
    visitor's MemoryStore on the cloud)."""
    from . import storage
    from .hospital import Workspace, slugify
    d = DEMOS[key]
    store = store or storage.DiskStore(root or C.HOSPITALS_DIR)
    store.remove(slugify(d["name"]))
    snap = (C.DEMO_DIR / d["file"].replace(".csv", "_national.csv")).relative_to(C.ROOT).as_posix()
    ws = Workspace.create(d["name"], store=store, demo=key, national_snapshot=snap, note=DEMO_UI_NOTE)
    ws.upload(C.DEMO_DIR / d["file"], d["file"])
    from .prepare import save_settings
    save_settings(ws, DEMO_SETTINGS[key], demo=True)            # example settings, marked as demo
    return ws


def main():
    last, notes = build_demo_data()
    print(f"Demo hospitals written to data/demo/ (latest week {last}).", *notes)
    info = train_demo_backtest_model()
    print("Demo backtest model saved:", json.dumps(info["training"]))
