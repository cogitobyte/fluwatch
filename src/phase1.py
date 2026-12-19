"""Phase 1: a LOCATION-FREE forecasting model, and the evidence that it works.

    python run.py phase1           all experiments (about 10-20 minutes)
    python run.py phase1 --quick   skips C and D

Steps
  0. Build the state dataset: lines -> bands -> location-free features (+ the old features, for comparison)
  1. Choose hyperparameters with the existing ROLLING validation (6 mock-exam seasons). Never the test set.
  A. Locked test 2023-24..2025-26, all states: current state model vs location-free models vs baselines.
     "Does removing location identity cost accuracy?"
  B. Leave-states-out (5 folds of states): train on some states, test on states never seen.
     "Does it work on a location it never saw?"
  C. Small-hospital noise: held-out states thinned to 500 / 1,000 / 3,000 visits a week (5 seeds).
     "How much does accuracy drop for a small site?"
  D. Short history: thinned hospitals (1,000 visits) with only 1, 2, 3 seasons of their own history,
     falling back to the state's lines when the rule can't make their own; hospital level x0.7 / x1.0 / x1.5.
     "How much history does a hospital need to upload?"
  6. Train the chosen model on all complete seasons of all states and save it to models/flu/.

Outputs: data/processed/phase1/*.csv, reports/phase1_results.md, models/flu/*.
"""
import json
import os
import time
from datetime import date

os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count()))   # silences a harmless joblib warning on Windows

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from . import config as C
from .features import add_targets, build_features
from .features_relative import (add_relative_targets, allowed_features, build_relative_features,
                                national_context)
from .labels import add_labels, band, compute_lines, provisional_lines
from .load import load_all
from .models import make_models, score_detailed, train_rows
from .profiles import FLU
from .simulate import thin_to_hospital
from .train import current_season

P = FLU                                   # the disease profile used throughout
FEATS = allowed_features(P)               # the ONLY inputs of the location-free model
SM_COLS = ["sm_" + c for c in C.FEATURE_COLS]   # the old state model's features, kept under a prefix
TEST_START = C.FINAL_TEST[0]

N_FOLDS = 5
SEEDS = [0, 1, 2, 3, 4]
SIZES = [500, 1000, 3000]                 # hospital visits per week (test C)
D_SIZE = 1000                             # hospital size used in test D
SCALES = [0.7, 1.0, 1.5]                  # hospital level vs its state (GP clinic / same / ER-heavy)
HISTORY = [1, 2, 3, "full"]               # seasons of own history (test D)

# Small hyperparameter grids. Chosen on rolling validation only.
GRIDS = {
    "Logistic regression": [{"C": c} for c in (0.1, 1.0, 10.0)],
    "Random forest": [{"min_samples_leaf": l, "max_depth": d} for l in (5, 20) for d in (None, 12)],
    "Gradient boosting": [{"learning_rate": lr, "max_depth": d} for lr in (0.05, 0.1) for d in (None, 4)],
}


def log(msg, t0=[time.time()]):
    print(f"[{time.time() - t0[0]:6.0f}s] {msg}", flush=True)


# ---------------------------------------------------------------- models

def make_lf_model(name, params):
    """A location-free model: NO one-hot, just the allowed features. All class-balanced."""
    if name == "Logistic regression":
        return Pipeline([("scale", StandardScaler()),
                         ("clf", LogisticRegression(max_iter=3000, class_weight="balanced", **params))])
    if name == "Random forest":
        return Pipeline([("clf", RandomForestClassifier(n_estimators=300, class_weight="balanced_subsample",
                                                        n_jobs=-1, random_state=C.RANDOM_STATE, **params))])
    if name == "Gradient boosting":
        return Pipeline([("clf", HistGradientBoostingClassifier(class_weight="balanced",
                                                                random_state=C.RANDOM_STATE, **params))])
    raise ValueError(name)


def state_model_X(d):
    """Inputs for the CURRENT state model: its 20 features (original values) + the state name."""
    return d[SM_COLS].set_axis(C.FEATURE_COLS, axis=1).assign(state=d["state"].values)


# ---------------------------------------------------------------- step 0: data

def build_state_frame():
    """Every state-week with lines, band, location-free features, old features and targets."""
    df = add_labels(load_all(), P)                         # same lines as always (shared compute_lines)
    nat = national_context(df)
    old = add_targets(build_features(df))                  # the current model's features
    rel = add_relative_targets(build_relative_features(df.assign(signal=df["ili"]), nat, "state", P), "state", P)
    sm = old[["state", "yw"] + C.FEATURE_COLS].rename(columns=dict(zip(C.FEATURE_COLS, SM_COLS)))
    frame = rel.merge(sm, on=["state", "yw"], how="left")
    return df, nat, frame


def modelling_rows(frame):
    """Complete seasons only (no 2020-21, no current season), rows where BOTH feature sets exist,
    so the state model and the location-free model are always scored on the same rows."""
    excluded = C.EXCLUDE_FROM_MODELLING + [s for s in [current_season(frame)] if s]
    data = frame.dropna(subset=FEATS + SM_COLS + ["label"])
    return data[~data["season"].isin(excluded)].copy(), excluded


def typical_line_gap(frame, excluded):
    """Median High/epidemic line ratio over every state-season (in the modelling seasons) with both lines.
    Used for a hospital's provisional High line; stored in the FLU profile and the model card."""
    lines = frame[~frame["season"].isin(excluded)].drop_duplicates(["state", "season"])
    lines = lines.dropna(subset=["epi_thr", "high_thr"])
    return round(float((lines["high_thr"] / lines["epi_thr"]).median()), 3), len(lines)


# ---------------------------------------------------------------- step 1: rolling validation

def tune(data):
    """Mock exams: train on seasons before s, test on s, for each rolling season and each grid setting.
    Pick, per model and horizon, the setting with the best MEAN macro-F1. Test seasons are never used."""
    rows = []
    for h in C.HORIZONS:
        target = f"target_h{h}"
        d = data.dropna(subset=[target])
        for s in C.ROLLING_SEASONS:
            train, test = train_rows(d, h, s), d[d["season"] == s]
            rows.append({"horizon": h, "season": s, "model": "Persistence", "params": "",
                         **score_detailed(test[target], test["label"], test["label"])})
            for name, grid in GRIDS.items():
                for params in grid:
                    m = make_lf_model(name, params).fit(train[FEATS], train[target])
                    rows.append({"horizon": h, "season": s, "model": name, "params": json.dumps(params),
                                 **score_detailed(test[target], m.predict(test[FEATS]), test["label"])})
        log(f"rolling validation done: h={h}")
    res = pd.DataFrame(rows)

    means = (res[res["model"] != "Persistence"].groupby(["horizon", "model", "params"])
             [["macro_F1", "High_recall", "F1_High"]].mean().reset_index())
    best = {}
    for (h, name), g in means.groupby(["horizon", "model"]):
        best.setdefault(int(h), {})[name] = json.loads(g.loc[g["macro_F1"].idxmax(), "params"])
    return res, means, best


F1_TOLERANCE = 0.01      # "as good as the best" = rolling h1 macro-F1 within 0.01 of the best family


def select_family(rolling, best):
    """Pick the deployed model family from ROLLING VALIDATION ONLY (the test seasons are never used).

    Rule (early warning is the product's purpose):
      among families whose rolling h1 macro-F1 (at their chosen setting) is within 0.01 of the best,
      pick the one that catches the most jumps into High (rolling validation, h1).
    The original rule (best macro-F1 averaged over both horizons) is also computed, so the report can
    show that it would have picked a different model.

    Returns (family, original_family, table with one row per family).
    """
    rows = []
    for name in GRIDS:
        r = {"model": name}
        for h in C.HORIZONS:
            g = rolling[(rolling["horizon"] == h) & (rolling["model"] == name)
                        & (rolling["params"] == json.dumps(best[h][name]))]
            r[f"macro_F1_h{h}"] = round(g["macro_F1"].mean(), 3)
            r[f"jumps_h{h}"] = f"{int(g['turns_caught'].sum())} / {int(g['turns_total'].sum())}"
            r[f"_jumps_h{h}"] = int(g["turns_caught"].sum())
        r["macro_F1_mean_h1_h2"] = round(np.mean([r[f"macro_F1_h{h}"] for h in C.HORIZONS]), 4)
        rows.append(r)
    t = pd.DataFrame(rows)
    t["within_0.01_of_best_h1"] = t["macro_F1_h1"] >= t["macro_F1_h1"].max() - F1_TOLERANCE
    family = t[t["within_0.01_of_best_h1"]].sort_values("_jumps_h1", ascending=False)["model"].iloc[0]
    original = t.loc[t["macro_F1_mean_h1_h2"].idxmax(), "model"]
    return family, original, t.drop(columns=[c for c in t.columns if c.startswith("_")])


# ---------------------------------------------------------------- A: locked test

def experiment_a(data, best):
    rows, preds = [], []
    for h in C.HORIZONS:
        target = f"target_h{h}"
        d = data.dropna(subset=[target])
        train, test = train_rows(d, h, TEST_START), d[d["season"].isin(C.FINAL_TEST)]
        y, now = test[target], test["label"]
        rows.append({"horizon": h, "model": "Persistence", **score_detailed(y, now, now)})
        rows.append({"horizon": h, "model": "Seasonal naive",
                     **score_detailed(y, test[f"snaive_h{h}"].fillna("Low"), now)})
        sm = make_models()["Gradient boosting"].fit(state_model_X(train), train[target])
        rows.append({"horizon": h, "model": "State model GB (current)",
                     **score_detailed(y, sm.predict(state_model_X(test)), now)})
        for name in GRIDS:
            m = make_lf_model(name, best[h][name]).fit(train[FEATS], train[target])
            pred = m.predict(test[FEATS])
            rows.append({"horizon": h, "model": f"Location-free {name}", **score_detailed(y, pred, now)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- B: leave-states-out

def state_folds(states, n_folds=N_FOLDS, seed=C.RANDOM_STATE):
    """Split the states into 5 fixed groups with GroupKFold (one group per state).
    The states are put in a fixed random order first (seed 42), so the folds are reproducible."""
    states = np.array(sorted(states))
    order = np.random.RandomState(seed).permutation(len(states))
    shuffled = states[order]
    return [sorted(str(x) for x in shuffled[test_idx]) for _, test_idx in
            GroupKFold(n_splits=n_folds).split(shuffled, groups=shuffled)]


def fold_split(data, h, held_out):
    """Training rows: training seasons of the TRAINING states only (with the target-season purge).
    Test rows: the locked test seasons of the HELD-OUT states."""
    d = data.dropna(subset=[f"target_h{h}"])
    train = train_rows(d[~d["state"].isin(held_out)], h, TEST_START)
    test = d[d["state"].isin(held_out) & d["season"].isin(C.FINAL_TEST)]
    return train, test


def experiment_b(data, best, family, folds):
    rows, fold_models = [], {}
    for k, held_out in enumerate(folds):
        for h in C.HORIZONS:
            target = f"target_h{h}"
            train, test = fold_split(data, h, held_out)
            m = make_lf_model(family, best[h][family]).fit(train[FEATS], train[target])
            fold_models[(k, h)] = m
            y, now = test[target], test["label"]
            rows.append({"fold": k, "horizon": h, "model": f"Location-free {family}",
                         **score_detailed(y, m.predict(test[FEATS]), now)})
            rows.append({"fold": k, "horizon": h, "model": "Persistence", **score_detailed(y, now, now)})
        log(f"B fold {k + 1}/{len(folds)} done ({len(held_out)} held-out states)")
    return pd.DataFrame(rows), fold_models


def b_verdict(b):
    """'Clearly below persistence' = on average lower, AND lower by more than the fold-to-fold spread
    of the difference. Returns {horizon: (mean diff, sd diff, clearly_below)}."""
    out = {}
    for h, g in b.groupby("horizon"):
        piv = g.pivot(index="fold", columns="model", values="macro_F1")
        diff = piv.drop(columns="Persistence").iloc[:, 0] - piv["Persistence"]
        out[h] = (round(diff.mean(), 3), round(diff.std(), 3), bool(diff.mean() + diff.std() < 0))
    return out


# ---------------------------------------------------------------- simulated hospitals (C and D)

def hospital_lines(hosp):
    """Each simulated hospital's OWN lines, from its own (noisy) series, with the shared compute_lines."""
    parts = [compute_lines(d, d["nonflu"], P).assign(state=st) for st, d in hosp.groupby("state")]
    return pd.concat(parts, ignore_index=True)[["state", "season", "epi_thr", "high_thr"]]


def finish_hospital_frame(hosp, nat, true_targets):
    """Band -> location-free features -> targets, plus the TRUE state band ahead (extra column in C)."""
    hosp = hosp.copy()
    hosp["label"] = band(hosp["signal"], hosp["epi_thr"], hosp["high_thr"])
    hosp = add_relative_targets(build_relative_features(hosp, nat, "state", P), "state", P)
    return hosp.merge(true_targets, on=["state", "yw"], how="left")


def simulate(df, nat, true_targets, size, seed, scale=1.0):
    """Thin every state to hospital size and rebuild lines, bands and features from the thinned series."""
    hosp = thin_to_hospital(df.drop(columns=["epi_thr", "high_thr", "label"]), size, seed, scale, P)
    hosp = hosp.merge(hospital_lines(hosp), on=["state", "season"], how="left")
    return finish_hospital_frame(hosp, nat, true_targets)


def predict_held_out(hosp, fold_models, folds, h, target_col):
    """Predict each held-out state's test rows with the B model that never saw that state."""
    out = []
    for k, held_out in enumerate(folds):
        t = hosp[hosp["state"].isin(held_out) & hosp["season"].isin(C.FINAL_TEST)]
        t = t.dropna(subset=FEATS + ["label", target_col])
        if len(t):
            out.append(t.assign(fold=k, pred=fold_models[(k, h)].predict(t[FEATS])))
    return pd.concat(out, ignore_index=True)


def experiment_c(df, nat, true_targets, fold_models, folds):
    rows = []
    for size in SIZES:
        for seed in SEEDS:
            hosp = simulate(df, nat, true_targets, size, seed)
            for h in C.HORIZONS:
                p = predict_held_out(hosp, fold_models, folds, h, f"target_h{h}")
                for k, g in p.groupby("fold"):
                    y, now = g[f"target_h{h}"], g["label"]
                    vs = g.dropna(subset=[f"true_target_h{h}"])          # (b) extra: vs the TRUE state band
                    base = {"size": size, "seed": seed, "fold": k, "horizon": h}
                    for model, pred, pred_vs in [("Location-free", g["pred"], vs["pred"]),
                                                 ("Persistence", now, vs["label"])]:
                        extra = score_detailed(vs[f"true_target_h{h}"], pred_vs, vs["label"])
                        rows.append({**base, "model": model, **score_detailed(y, pred, now),          # (a) main
                                     "macro_F1_vs_state": extra["macro_F1"],
                                     "High_recall_vs_state": extra["High_recall"]})
            log(f"C size={size} seed={seed} done")
    return pd.DataFrame(rows)


def usable_window(all_seasons, s, k):
    """The k most recent USABLE seasons before s (COVID-excluded seasons are skipped, because the
    rule can't use them anyway). Simulates 'the hospital uploaded k usable seasons of history'."""
    skip = set(P.epi_exclude) | set(P.peak_exclude)
    return [x for x in all_seasons if x < s and x not in skip][-k:]


def short_history_lines(hosp, state_lines, k):
    """Lines for the test seasons from only the last k usable seasons of the hospital's own series.
    If the rule can't make BOTH lines from that, use the state's lines for that season (fallback)."""
    all_seasons = sorted(hosp["season"].unique())
    rows = []
    for st, d in hosp.groupby("state"):
        for s in C.FINAL_TEST:
            window = d[d["season"].isin(usable_window(all_seasons, s, k))]
            own = compute_lines(window, window["nonflu"], P, seasons=[s]).iloc[0]
            if pd.notna(own["epi_thr"]) and pd.notna(own["high_thr"]):
                rows.append({"state": st, "season": s, "epi_k": own["epi_thr"], "high_k": own["high_thr"], "fallback": False})
            else:
                sl = state_lines.get((st, s), (np.nan, np.nan))
                rows.append({"state": st, "season": s, "epi_k": sl[0], "high_k": sl[1], "fallback": True,
                             "why": own["reason"]})
    return pd.DataFrame(rows)


def experiment_d(df, nat, true_targets, fold_models, folds):
    """Truth for every case = the band under the hospital's OWN full-history lines (what its lines
    really are). The cases differ only in which lines the model is given at prediction time."""
    state_lines = {(r.state, r.season): (r.epi_thr, r.high_thr)
                   for r in df[["state", "season", "epi_thr", "high_thr"]].drop_duplicates().itertuples()}
    rows, fallback_rows = [], []
    for scale in SCALES:
        for seed in SEEDS:
            full = simulate(df, nat, true_targets, D_SIZE, seed, scale)
            truth = full[["state", "yw"] + [f"target_h{h}" for h in C.HORIZONS]].rename(
                columns={f"target_h{h}": f"truth_h{h}" for h in C.HORIZONS})
            cases = {}
            for k in HISTORY:
                if k == "full":
                    fr = full
                else:
                    kl = short_history_lines(full, state_lines, k)
                    fallback_rows.append(kl.assign(k=k, scale=scale, seed=seed))
                    fr = full.drop(columns=[c for c in full.columns if c.startswith(("target_", "snaive_"))])
                    fr = fr.merge(kl[["state", "season", "epi_k", "high_k"]], on=["state", "season"], how="left")
                    test_rows = fr["season"].isin(C.FINAL_TEST)        # only the test seasons get short-history lines
                    fr.loc[test_rows, "epi_thr"] = fr.loc[test_rows, "epi_k"]
                    fr.loc[test_rows, "high_thr"] = fr.loc[test_rows, "high_k"]
                    fr = finish_hospital_frame(fr.drop(columns=["epi_k", "high_k", "true_target_h1",
                                                                "true_target_h2"]), nat, true_targets)
                cases[k] = fr.drop(columns=[c for c in fr.columns if c.startswith("truth_")]).merge(
                    truth, on=["state", "yw"], how="left")
            for h in C.HORIZONS:
                preds = {k: predict_held_out(fr, fold_models, folds, h, f"truth_h{h}") for k, fr in cases.items()}
                # score every case on the SAME rows (rows available in all four cases)
                common = set.intersection(*[set(zip(p["state"], p["yw"])) for p in preds.values()])
                for k, p in preds.items():
                    p = p[[key in common for key in zip(p["state"], p["yw"])]]
                    y, now = p[f"truth_h{h}"], p["label"]
                    base = {"history": str(k), "scale": scale, "seed": seed, "horizon": h}
                    rows.append({**base, "model": "Location-free", **score_detailed(y, p["pred"], now)})
                    rows.append({**base, "model": "Persistence", **score_detailed(y, now, now)})
            log(f"D scale={scale} seed={seed} done")
    return pd.DataFrame(rows), pd.concat(fallback_rows, ignore_index=True)


# ---------------------------------------------------------------- D2: provisional lines (Phase 2)

D2_HISTORY = [1, 2]
D2_CASES = ["Provisional own lines", "State lines (reference)", "Full own lines"]
D2_STOP = -0.02          # stop if provisional is on average more than 0.02 macro-F1 below the state-line reference


def d2_lines(hosp, state_lines, k):
    """For each hospital and test season: provisional own lines from the last k usable seasons, and the
    state's lines (reference only; the product does NOT use state lines for hospitals)."""
    all_seasons = sorted(hosp["season"].unique())
    rows = []
    for st, d in hosp.groupby("state"):
        for s in C.FINAL_TEST:
            window = d[d["season"].isin(usable_window(all_seasons, s, k))]
            epi, high, reason, nq = provisional_lines(window, window["nonflu"], s, P)
            sl = state_lines.get((st, s), (np.nan, np.nan))
            rows.append({"state": st, "season": s, "prov_epi": epi, "prov_high": high, "quiet_weeks": nq,
                         "prov_available": pd.notna(epi), "state_epi": sl[0], "state_high": sl[1]})
    return pd.DataFrame(rows)


def frame_with_test_lines(full, lines, epi_col, high_col, nat, true_targets):
    """The thinned hospital frame with the TEST seasons' lines replaced, then bands/features rebuilt."""
    fr = full.drop(columns=[c for c in full.columns if c.startswith(("target_", "snaive_", "true_target_"))])
    fr = fr.merge(lines[["state", "season", epi_col, high_col]], on=["state", "season"], how="left")
    test_rows = fr["season"].isin(C.FINAL_TEST)
    fr.loc[test_rows, "epi_thr"] = fr.loc[test_rows, epi_col]
    fr.loc[test_rows, "high_thr"] = fr.loc[test_rows, high_col]
    return finish_hospital_frame(fr.drop(columns=[epi_col, high_col]), nat, true_targets)


def experiment_d2(df, nat, true_targets, fold_models, folds):
    """Like D (thinned hospitals, 1,000 visits/week, levels x0.7/x1.0/x1.5, 5 seeds), for 1 and 2 seasons of
    history: provisional own lines vs the old state-line fallback vs full own lines.
    Truth = the band under the hospital's own full-history lines. Same rows for every case: hospital-seasons
    where provisional lines can't be made (fewer than 12 quiet weeks) are left out of all cases and counted."""
    state_lines = {(r.state, r.season): (r.epi_thr, r.high_thr)
                   for r in df[["state", "season", "epi_thr", "high_thr"]].drop_duplicates().itertuples()}
    rows, avail = [], []
    for scale in SCALES:
        for seed in SEEDS:
            full = simulate(df, nat, true_targets, D_SIZE, seed, scale)
            truth = full[["state", "yw"] + [f"target_h{h}" for h in C.HORIZONS]].rename(
                columns={f"target_h{h}": f"truth_h{h}" for h in C.HORIZONS})
            for k in D2_HISTORY:
                kl = d2_lines(full, state_lines, k)
                avail.append(kl.assign(k=k, scale=scale, seed=seed))
                ok = set(zip(kl.loc[kl["prov_available"], "state"], kl.loc[kl["prov_available"], "season"]))
                cases = {"Provisional own lines": frame_with_test_lines(full, kl, "prov_epi", "prov_high", nat, true_targets),
                         "State lines (reference)": frame_with_test_lines(full, kl, "state_epi", "state_high", nat, true_targets),
                         "Full own lines": full}
                for h in C.HORIZONS:
                    preds = {}
                    for name, fr in cases.items():
                        fr = fr.drop(columns=[c for c in fr.columns if c.startswith("truth_")]).merge(
                            truth, on=["state", "yw"], how="left")
                        p = predict_held_out(fr, fold_models, folds, h, f"truth_h{h}")
                        preds[name] = p[[key in ok for key in zip(p["state"], p["season"])]]
                    common = set.intersection(*[set(zip(p["state"], p["yw"])) for p in preds.values()])
                    for name, p in preds.items():
                        p = p[[key in common for key in zip(p["state"], p["yw"])]]
                        rows.append({"history": k, "scale": scale, "seed": seed, "horizon": h, "lines": name,
                                     **score_detailed(p[f"truth_h{h}"], p["pred"], p["label"])})
            log(f"D2 scale={scale} seed={seed} done")
    return pd.DataFrame(rows), pd.concat(avail, ignore_index=True)


def d2_verdict(d2):
    """Average (over the 6 cells: 3 levels x 2 horizons) of provisional minus state-line macro-F1, per history."""
    m = d2.groupby(["history", "scale", "horizon", "lines"])["macro_F1"].mean().unstack("lines")
    diff = (m["Provisional own lines"] - m["State lines (reference)"]).groupby("history").mean()
    return {int(k): (round(float(v), 3), bool(v < D2_STOP)) for k, v in diff.items()}


def d2_matched_note(d2):
    """The average hides where the gain comes from: say what happens at the MATCHING level (x1.0)."""
    m = d2.groupby(["history", "scale", "horizon", "lines"])["macro_F1"].mean().unstack("lines")
    diff = m["Provisional own lines"] - m["State lines (reference)"]
    at1 = diff.xs(1.0, level="scale")
    away = diff[diff.index.get_level_values("scale") != 1.0]
    return ("when the hospital's level matches its state (x1.0), provisional lines score LOWER than state lines ("
            + "; ".join(f"{k} season(s): {at1[(k, 1)]:+.3f} at 1 week, {at1[(k, 2)]:+.3f} at 2 weeks"
                        for k in sorted(at1.index.get_level_values(0).unique()))
            + f"). The average gain comes from mismatched levels (range {away.min():+.3f} to {away.max():+.3f}), "
            "where state lines either miss most High weeks (x0.7) or raise many false High alarms (x1.5). "
            "Provisional lines are steadier across levels, not better at the matching level; "
            "full own lines (3+ seasons) beat both.")


def d2_table(d2):
    """Every cell: history x level x horizon, the three line choices side by side."""
    g = d2.groupby(["history", "scale", "horizon", "lines"]).agg(
        f1=("macro_F1", "mean"), sd=("macro_F1", "std"), hr=("High_recall", "mean"),
        fa=("false_alarms", "sum")).reset_index()
    g["fa"] = g["fa"] / len(SEEDS)
    rows = []
    for (k, sc, h), c in g.groupby(["history", "scale", "horizon"]):
        c = c.set_index("lines")
        prov, ref, full = (c.loc[n] for n in D2_CASES)
        rows.append({"h": h, "history": f"{k} season(s)", "level": sc,
                     "macro-F1 provisional": pm(prov.f1, prov.sd), "macro-F1 state lines (ref)": pm(ref.f1, ref.sd),
                     "macro-F1 full own lines": pm(full.f1, full.sd), "provisional − state": f"{prov.f1 - ref.f1:+.3f}",
                     "High recall prov / state": f"{prov.hr:.3f} / {ref.hr:.3f}",
                     "false High alarms prov / state": f"{prov.fa:.0f} / {ref.fa:.0f}"})
    return pd.DataFrame(rows).sort_values(["history", "h", "level"])


def run_d2():
    """`python run.py phase1 --d2`: rebuild the B fold models (deployed family and settings from the model card),
    run D2, store the typical line gap and D2 results in the model card, regenerate the report."""
    log("D2: building the state dataset and the leave-states-out fold models...")
    df, nat, frame = build_state_frame()
    data, excluded = modelling_rows(frame)
    card_path = C.MODEL_DIR / P.name / "model_card.json"
    card = json.loads(card_path.read_text())
    family = card["model"]
    best = {h: {family: card["hyperparameters"][f"h{h}"]} for h in C.HORIZONS}
    folds = state_folds(data["state"].unique())
    _, fold_models = experiment_b(data, best, family, folds)
    true_targets = frame[["state", "yw"] + [f"target_h{h}" for h in C.HORIZONS]].rename(
        columns={f"target_h{h}": f"true_target_h{h}" for h in C.HORIZONS})
    gap, n = typical_line_gap(frame, excluded)
    if abs(gap - P.typical_line_gap) > 0.0005:
        raise SystemExit(f"Typical line gap in the data is {gap}, but the FLU profile says {P.typical_line_gap}.")
    log(f"D2: typical line gap = {gap} (median over {n} state-seasons); running 2 histories x 3 levels x 5 seeds...")
    d2, avail = experiment_d2(df, nat, true_targets, fold_models, folds)
    d2.to_csv(C.PHASE1_DIR / "d2_provisional_lines.csv", index=False)
    avail.to_csv(C.PHASE1_DIR / "d2_lines.csv", index=False)
    verdict = d2_verdict(d2)
    card["typical_line_gap"] = {"value": gap, "state_seasons": n,
                                "definition": "median high_thr / epi_thr over state-seasons with both lines, "
                                              "modelling seasons (no 2020-21, no current season)"}
    card["metrics"]["D2_provisional_lines"] = {
        "table": d2_table(d2).to_dict(orient="records"),
        "mean_provisional_minus_state_lines": {f"{k} season(s)": v[0] for k, v in verdict.items()}}
    card_path.write_text(json.dumps(card, indent=2, default=str))
    report_only()
    for k, (v, bad) in verdict.items():
        log(f"D2 {k} season(s): provisional - state lines = {v:+.3f} macro-F1 (6-cell mean){'  -> CLEARLY WORSE' if bad else ''}")
    return d2, verdict


# ---------------------------------------------------------------- 6: final model

def train_final(data, best, family, excluded, card_metrics, original_family=None, selection=None):
    out_dir = C.MODEL_DIR / P.name
    out_dir.mkdir(parents=True, exist_ok=True)
    seasons = {}
    for h in C.HORIZONS:
        d = data.dropna(subset=[f"target_h{h}"])
        m = make_lf_model(family, best[h][family]).fit(d[FEATS], d[f"target_h{h}"])
        joblib.dump(m, out_dir / f"model_h{h}.joblib")
        seasons[f"h{h}"] = {"seasons": sorted(d["season"].unique()), "rows": int(len(d))}
    card = {
        "name": "Location-free flu activity band classifier",
        "profile": P.name,
        "version": date.today().isoformat(),
        "model": family,
        "predicts": "The band (Low/Medium/High, shown as Normal/Elevated/High) 1 and 2 weeks ahead for ANY "
                    "location, judged against that location's own epidemic and High lines",
        "intended_use": "Educational surveillance prototype. NOT for diagnosis, NOT a pandemic forecast.",
        "features": FEATS,
        "training_data": seasons,
        "excluded_seasons": excluded,
        "hyperparameters": {f"h{h}": best[h][family] for h in C.HORIZONS},
        "hyperparameter_selection": "Within each model family: the setting with the best mean macro-F1 over the "
                                    "rolling validation seasons " + ", ".join(C.ROLLING_SEASONS)
                                    + " (all states), per horizon. The test seasons were never used.",
        "model_selection": {
            "rule": "Among families whose rolling-validation h1 macro-F1 is within 0.01 of the best, pick the one "
                    "that catches the most jumps into High (rolling validation, h1). Test seasons never used.",
            "selected": family,
            "original_rule": "Best rolling macro-F1 averaged over h1 and h2",
            "original_rule_choice": original_family,
            "why_changed": "The original rule picked the family that caught far fewer jumps into High on rolling "
                           "validation; early warning is the product's purpose. The rule was changed after the "
                           "first full run, but the gap is visible on validation alone.",
            "rolling_validation_table": None if selection is None else selection.to_dict(orient="records"),
        },
        "metrics": card_metrics,
        "known_limits": [
            "A location needs its own epidemic and High lines: 3 usable past seasons (and 20+ quiet weeks) "
            "for the epidemic line and 3+ past peaks for the High line. Otherwise state lines must be used.",
            "Small sites have noisy weekly %ILI; accuracy drops as weekly visits fall (see test C).",
            "Hospital tests C and D use SIMULATED hospitals (binomial thinning of real states), not real hospital data.",
            "%ILI includes non-flu viruses (COVID, RSV), which can cause false alerts.",
            "CDC revises recent weeks; training used final revised values.",
            "Quiet (non-flu) weeks come from NATIONAL lab data, applied to every location.",
        ],
        "sklearn_version": sklearn.__version__,
    }
    (out_dir / "model_card.json").write_text(json.dumps(card, indent=2, default=str))
    return card


# ---------------------------------------------------------------- report

def md_table(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if (isinstance(v, float) and np.isnan(v)) else str(v) for v in r) + " |")
    return "\n".join(lines)


def pm(mean, sd):
    return f"{mean:.3f} ± {sd:.3f}"


def summarise_folds(df, keys):
    """Mean ± SD of the main metrics across folds (and seeds), and turning points / false alarms
    summed over folds (then averaged over seeds)."""
    out = []
    for key, g in df.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        nseeds = g["seed"].nunique() if "seed" in g else 1
        row = dict(zip(keys, key))
        row["macro-F1"] = pm(g["macro_F1"].mean(), g["macro_F1"].std())
        row["High recall"] = pm(g["High_recall"].mean(), g["High_recall"].std())
        for b in C.BANDS:
            row[f"F1 {b}"] = round(g[f"F1_{b}"].mean(), 3)
        row["jumps into High caught"] = f"{g['turns_caught'].sum() / nseeds:.0f} / {g['turns_total'].sum() / nseeds:.0f}"
        row["false High alarms"] = round(g["false_alarms"].sum() / nseeds)
        if "macro_F1_vs_state" in g:
            row["macro-F1 vs true state band"] = pm(g["macro_F1_vs_state"].mean(), g["macro_F1_vs_state"].std())
        out.append(row)
    return pd.DataFrame(out)


def a_tables(a):
    main, per_class = [], []
    for r in a.itertuples():
        main.append({"h": r.horizon, "model": r.model, "macro-F1": r.macro_F1, "High recall": r.High_recall,
                     "jumps into High caught": f"{r.turns_caught} / {r.turns_total}", "false High alarms": r.false_alarms})
        per_class.append({"h": r.horizon, "model": r.model,
                          **{f"{m} {b}": getattr(r, f"{m}_{b}") for b in C.BANDS for m in ("P", "R", "F1")}})
    return pd.DataFrame(main), pd.DataFrame(per_class)


def write_report(ctx):
    """Build reports/phase1_results.md from the numbers. Every sentence is filled from results."""
    C.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    fam, best = ctx["family"], ctx["best"]
    L = ["# Phase 1 results: location-free model", "",
         f"_Generated automatically by `python run.py phase1{' --quick' if ctx['quick'] else ''}` on "
         f"{date.today().isoformat()}. Do not edit by hand: re-run to refresh._", "",
         f"- Disease profile: **{P.name}**. Locked test seasons: {', '.join(C.FINAL_TEST)}. "
         f"Rolling validation seasons: {', '.join(C.ROLLING_SEASONS)}.",
         f"- Location-free features ({len(FEATS)}): `{'`, `'.join(FEATS)}`.",
         "- *Jumps into High* = weeks that are not High now but are High h weeks later. "
         "*False High alarms* = High predicted, not High in reality.", ""]

    if "summary" in ctx:
        L += ["## Summary in plain English", ""] + [f"{i + 1}. {s}" for i, s in enumerate(ctx["summary"])] + [""]
        if "recommendation" in ctx:
            L += [f"**Recommended minimum history for a hospital:** {ctx['recommendation']}", ""]

    if "selection" in ctx:
        sel = ctx["selection"]
        j = sel.set_index("model")["jumps_h1"]
        L += ["## Model selection", "",
              f"**Deployed model: location-free {fam}.** Rule: among the model families whose rolling-validation "
              f"1-week macro-F1 is within {F1_TOLERANCE} of the best, pick the one that catches the most jumps into "
              "High (rolling validation, 1 week ahead). The test seasons are not used.", ""]
        if ctx["original_family"] != fam:
            L += [f"*Why the rule changed:* the original rule (best rolling macro-F1 averaged over both horizons) "
                  f"picked **{ctx['original_family']}**. We changed the rule after seeing that "
                  f"{ctx['original_family']} catches far fewer jumps into High, which is what an early-warning tool is "
                  f"for. The gap is visible on validation alone ({j[ctx['original_family']]} vs {j[fam]} jumps caught), "
                  "so the choice does not rely on the test set. Both models stay in the tables below (A shows every "
                  "family); the first full run with the original choice is in git history and in "
                  "`data/processed/phase1/archive_rf_selection/`.", ""]
        L += [md_table(sel.rename(columns={"macro_F1_mean_h1_h2": "mean macro-F1 (h1, h2)"})), ""]

    L += ["## Hyperparameters (chosen by rolling validation)", "",
          "Within each family, the setting with the best mean macro-F1 over the 6 rolling seasons, per horizon.", ""]
    t = ctx["means"].copy()
    t["chosen"] = [json.dumps(best[r.horizon][r.model]) == r.params for r in t.itertuples()]
    t = t[t["chosen"]].drop(columns="chosen").round(3).rename(columns={"horizon": "h", "params": "chosen setting"})
    pers = ctx["rolling"][ctx["rolling"]["model"] == "Persistence"].groupby("horizon")[["macro_F1", "High_recall", "F1_High"]].mean().round(3)
    for h, r in pers.iterrows():
        t = pd.concat([t, pd.DataFrame([{"h": h, "model": "Persistence", "chosen setting": "",
                                         "macro_F1": r.macro_F1, "High_recall": r.High_recall, "F1_High": r.F1_High}])])
    L += [md_table(t.sort_values(["h", "model"])), ""]

    main, per_class = a_tables(ctx["a"])
    L += ["## A. Locked test, all states", "", "*Does removing location identity cost accuracy?* "
          "All models are scored on exactly the same state-weeks.", "", md_table(main), "",
          "Per-class precision (P), recall (R) and F1:", "", md_table(per_class), ""]

    L += ["## B. Leave-states-out (\"new hospital\" test)", "",
          f"*Does it work on a location it never saw?* {N_FOLDS} folds of states (GroupKFold by state, fixed seed "
          f"{C.RANDOM_STATE}). Each fold trains on the training seasons of the other states only and is tested on the "
          "locked test seasons of its held-out states. Mean ± SD across folds; persistence is scored on the same rows.", "",
          "*Note:* the hyperparameters were chosen with rolling validation using all states' validation seasons "
          "(never the test seasons), so the held-out states' **validation** seasons did influence the chosen "
          "settings. Their test seasons never did.", "",
          md_table(summarise_folds(ctx["b"], ["horizon", "model"]).rename(columns={"horizon": "h"})), "",
          "Difference location-free minus persistence (macro-F1, mean ± SD across folds): " +
          "; ".join(f"h{h}: {m:+.3f} ± {s:.3f}{' (CLEARLY BELOW)' if c else ''}"
                    for h, (m, s, c) in ctx["b_verdict"].items()), ""]
    L += ["Folds (held-out states):", ""] + [f"- Fold {k + 1}: {', '.join(f)}" for k, f in enumerate(ctx["folds"])] + [""]

    if "c" in ctx:
        L += ["## C. Small-hospital noise test", "",
              "*How much does accuracy drop for a small site?* The held-out states of each B fold are thinned to "
              "hospital size (binomial thinning, 5 seeds); lines, bands and features are rebuilt from the thinned "
              "series and the fold's model (which never saw that state) predicts. Main score: against the thinned "
              "series' **own** band (what the hospital would see). Extra column: against the **true state band**. "
              "Mean ± SD across folds × seeds; the *state (no thinning)* rows repeat B.", ""]
        c = summarise_folds(ctx["c"], ["horizon", "size", "model"])
        b = summarise_folds(ctx["b"].assign(size="state (no thinning)").replace(
            {"model": {f"Location-free {fam}": "Location-free"}}), ["horizon", "size", "model"])
        L += [md_table(pd.concat([c, b]).sort_values(["horizon"], kind="stable").rename(
            columns={"horizon": "h", "size": "visits / week"})), ""]

    if "d" in ctx:
        L += ["## D. Short-history test", "",
              f"*How much history does a hospital need to upload?* Thinned held-out states ({D_SIZE:,} visits/week, "
              "5 seeds). With 1, 2 or 3 seasons the lines come from only the most recent k **usable** seasons of the "
              "hospital's own series (COVID-excluded seasons are skipped); where the rule can't make both lines the "
              "**state's lines** are used instead. *Level* multiplies the hospital's flu-like share (0.7 ≈ GP clinic, "
              "1.5 ≈ ER-heavy hospital). The right answer is always the band under the hospital's own full-history "
              "lines. All cases are scored on the same rows.", "",
              "*Reading the table:* 1 and 2 seasons give identical numbers because both always fall back to the "
              "state's lines (the rule needs 3 usable seasons). *Jumps into High* are counted from the band the "
              "hospital sees **now** under the lines it was given, so their total differs between cases.", ""]
        fb = ctx["fallback"].groupby("k")["fallback"].mean().mul(100).round(0)
        L += ["Share of hospital-seasons that fell back to state lines: " +
              "; ".join(f"{k} season(s): {v:.0f}%" for k, v in fb.items()) + "; full history: 0%.", ""]
        d = ctx["d"].copy()
        d["history"] = d["history"].map(lambda k: "full" if k == "full" else f"{k} season(s)")
        L += [md_table(summarise_folds(d, ["horizon", "history", "scale", "model"]).rename(
            columns={"horizon": "h", "scale": "level"})), ""]

    if "d2" in ctx:
        d2, av = ctx["d2"], ctx["d2_avail"]
        v = d2_verdict(d2)
        L += ["## D2. Provisional lines for short histories (Phase 2)", "",
              "*Can a hospital with only 1-2 seasons use estimated (\"provisional\") lines of its own?* Same "
              f"setup as D (thinned held-out states, {D_SIZE:,} visits/week, 5 seeds, the right answer is the band "
              "under the hospital's own full-history lines). Provisional epidemic line = mean + 2 SD of **all** the "
              "hospital's quiet weeks in the last 1 or 2 usable seasons (at least "
              f"{P.provisional_min_quiet_weeks}); provisional High line = epidemic line × {P.typical_line_gap} "
              "(the median High/epidemic ratio over all state-seasons in the training data), at least 1.25×. "
              "The **state lines** column is a reference only: the product does not use state data for hospitals.", "",
              "Share of hospital-seasons where provisional lines could be made: " +
              "; ".join(f"{k} season(s): {100 * g['prov_available'].mean():.0f}%" for k, g in av.groupby("k")) +
              " (the others would show *Not enough history yet* and are left out of every column).", "",
              md_table(d2_table(d2)), "",
              "**Verdict:** " + "; ".join(
                  f"with {k} season(s), provisional lines score {m:+.3f} macro-F1 vs the state-line reference on "
                  f"average over the 6 cells{' — CLEARLY WORSE (stop rule: below ' + str(D2_STOP) + ')' if bad else ''}"
                  for k, (m, bad) in v.items()) + ". " +
              ("They are not clearly worse, and unlike state lines they need no knowledge of the hospital's region."
               if not any(b for _, b in v.values()) else "Phase 2 stops here, as agreed."), "",
              "*Read with care:* " + d2_matched_note(d2), ""]

    L += ["## Caveats", ""] + [f"- {c}" for c in caveats(ctx)] + [""]
    if ctx.get("stopped"):
        L += ["## STOPPED", "", ctx["stopped"], ""]
    (C.REPORTS_DIR / "phase1_results.md").write_text("\n".join(L), encoding="utf-8")


def caveats(ctx):
    """Known limits of these results, filled from the numbers where possible."""
    out = ["Tests C and D use **simulated** hospitals (real state counts thinned by binomial sampling), not real "
           "hospital data. Real hospitals may differ in ways thinning doesn't capture (case mix, reporting gaps).",
           "Quiet (non-flu) weeks come from **national** lab data and are applied to every location.",
           "Hyperparameters and the model family were chosen on all states' rolling-validation seasons, so in B the "
           "held-out states' validation seasons (never their test seasons) influenced those choices."]
    if ctx.get("original_family") and ctx["original_family"] != ctx["family"]:
        out.append("The model-selection rule was changed after the first full run (see *Model selection*); the "
                   "evidence for the change comes from validation seasons only.")
    if "d" in ctx:
        d = ctx["d"][(ctx["d"]["model"] == "Location-free") & (ctx["d"]["horizon"] == 1) & (ctx["d"]["scale"] == 1.0)]
        g = d.groupby("history").agg(f1=("macro_F1", "mean"), hr=("High_recall", "mean"),
                                     fa=("false_alarms", "sum")).assign(fa=lambda x: x["fa"] / len(SEEDS))
        own, fb = g.loc["3"], g.loc["1"]
        if own["f1"] < fb["f1"]:
            what = f"slightly lower macro-F1 ({own['f1']:.3f} vs {fb['f1']:.3f})"
        else:
            what = (f"similar macro-F1 ({own['f1']:.3f} vs {fb['f1']:.3f}) but lower High recall "
                    f"({own['hr']:.3f} vs {fb['hr']:.3f}), with fewer false High alarms ({own['fa']:.0f} vs {fb['fa']:.0f})")
        out.append("In D, when the hospital's level matches its state (x1.0, 1 week ahead), 3 seasons of own lines give "
                   f"{what} compared with the state-line fallback. Own lines trade a little of that for much more "
                   "stability across hospital levels (see summary line 5). A 3-season High line rests on only 3 "
                   "peaks, while the reference truth uses up to 5, which likely explains part of the difference.")
        out.append("In D, 1 and 2 seasons give identical results: both always fall back to the state's lines.")
    return out


def build_summary(ctx):
    """The 5-line plain-English summary and the history recommendation, written from the numbers."""
    fam, a = ctx["family"], ctx["a"]

    def a_f1(model, h):
        return float(a[(a["horizon"] == h) & (a["model"] == model)]["macro_F1"].iloc[0])

    lf = f"Location-free {fam}"
    s1 = ("Removing location identity: on the locked test the location-free model scores macro-F1 "
          f"{a_f1(lf, 1):.3f} (1 week) / {a_f1(lf, 2):.3f} (2 weeks) against {a_f1('State model GB (current)', 1):.3f} / "
          f"{a_f1('State model GB (current)', 2):.3f} for the current state model, a change of "
          f"{a_f1(lf, 1) - a_f1('State model GB (current)', 1):+.3f} / {a_f1(lf, 2) - a_f1('State model GB (current)', 2):+.3f}.")
    bv = ctx["b_verdict"]
    bm = ctx["b"].groupby(["horizon", "model"])["macro_F1"].mean()
    s2 = ("On states it never saw (leave-states-out) it scores " +
          " / ".join(f"{bm[(h, lf)]:.3f}" for h in C.HORIZONS) + " against " +
          " / ".join(f"{bm[(h, 'Persistence')]:.3f}" for h in C.HORIZONS) + " for persistence (1 / 2 weeks), i.e. " +
          " / ".join(f"{bv[h][0]:+.3f}" for h in C.HORIZONS) + "; " +
          ("it transfers to new locations." if all(bv[h][0] > 0 for h in C.HORIZONS)
           else "it does NOT consistently beat persistence on new locations."))
    lines = [s1, s2]
    if "c" in ctx:
        c = ctx["c"][ctx["c"]["model"] == "Location-free"].groupby(["horizon", "size"])["macro_F1"].mean()
        cp = ctx["c"][ctx["c"]["model"] == "Persistence"].groupby(["horizon", "size"])["macro_F1"].mean()
        lines.append("Noise from a small site: 1-week macro-F1 falls from " f"{bm[(1, lf)]:.3f} (whole state) to " +
                     ", ".join(f"{c[(1, s)]:.3f} at {s:,}" for s in reversed(SIZES)) +
                     " visits/week (persistence: " + ", ".join(f"{cp[(1, s)]:.3f}" for s in reversed(SIZES)) + ").")
    if "d" in ctx:
        d = ctx["d"][(ctx["d"]["model"] == "Location-free") & (ctx["d"]["horizon"] == 1)]
        dm = d.groupby(["history", "scale"])["macro_F1"].mean()
        fb = ctx["fallback"].groupby("k")["fallback"].mean()
        lines.append("History length (1,000 visits/week, 1 week ahead): with 1-2 seasons the rule can't make the "
                     "hospital's own lines, so its state's lines are used; that scores "
                     f"{dm[('1', 1.0)]:.3f} when the hospital's level matches its state but {dm[('1', 0.7)]:.3f} at x0.7 "
                     f"and {dm[('1', 1.5)]:.3f} at x1.5. With 3 seasons it gets its own lines "
                     f"({100 * (1 - fb[3]):.0f}% of the time) and scores {dm[('3', 0.7)]:.3f} / {dm[('3', 1.0)]:.3f} / "
                     f"{dm[('3', 1.5)]:.3f} (x0.7 / x1.0 / x1.5), against {dm[('full', 0.7)]:.3f} / "
                     f"{dm[('full', 1.0)]:.3f} / {dm[('full', 1.5)]:.3f} with full history.")
        lines.append("Own lines remove the level problem: the spread across levels shrinks from "
                     f"{max(dm[('1', sc)] for sc in SCALES) - min(dm[('1', sc)] for sc in SCALES):.3f} (state lines) to "
                     f"{max(dm[('3', sc)] for sc in SCALES) - min(dm[('3', sc)] for sc in SCALES):.3f} (3 own seasons); "
                     "the small gap left follows the number of flu-like visits (fewer at x0.7, so noisier, as in test C).")
        # recommendation: the smallest history within 0.02 macro-F1 of full history at EVERY level and BOTH horizons
        dd = ctx["d"][ctx["d"]["model"] == "Location-free"].groupby(["horizon", "history", "scale"])["macro_F1"].mean()
        ok = {k: all(dd[(h, k, sc)] >= dd[(h, "full", sc)] - 0.02 for h in C.HORIZONS for sc in SCALES)
              for k in ["1", "2", "3"]}
        rec = next((k for k in ["1", "2", "3"] if ok[k]), None)
        rule = "(rule: the smallest history whose macro-F1 is within 0.02 of full history at every level, for both horizons)"
        if rec:
            ctx["recommendation"] = (f"**{rec} usable season(s)** of weekly data {rule}. Fewer seasons rely on the "
                                     "state's lines and are only safe if the hospital's %ILI level matches its state's.")
        else:
            ctx["recommendation"] = (f"**more than 3 usable seasons**: no short history met the bar {rule}; "
                                     "upload as much history as possible (5 seasons gives the full High-line rule).")
    return lines[:5]


# ---------------------------------------------------------------- report only

def report_only():
    """Rebuild reports/phase1_results.md (and the model card's metrics) from the saved CSVs,
    without training anything. `python run.py phase1 --report`."""
    out = C.PHASE1_DIR
    rolling = pd.read_csv(out / "rolling_tuning.csv").fillna({"params": ""})
    means = (rolling[rolling["model"] != "Persistence"].groupby(["horizon", "model", "params"])
             [["macro_F1", "High_recall", "F1_High"]].mean().reset_index())
    card_path = C.MODEL_DIR / P.name / "model_card.json"
    card = json.loads(card_path.read_text())
    best = {}
    for (h, name), g in means.groupby(["horizon", "model"]):
        best.setdefault(int(h), {})[name] = json.loads(g.loc[g["macro_F1"].idxmax(), "params"])
    family, original, selection = select_family(rolling, best)
    if family != card["model"]:
        raise SystemExit(f"Saved model is {card['model']} but the selection rule picks {family}: "
                         "re-run `python run.py phase1` instead of --report.")
    b = pd.read_csv(out / "b_leave_states_out.csv")
    folds = [sorted(g["state"]) for _, g in pd.read_csv(out / "b_folds.csv").groupby("fold")]
    ctx = {"quick": False, "family": family, "original_family": original, "selection": selection,
           "best": best, "means": means, "rolling": rolling,
           "a": pd.read_csv(out / "a_locked_test.csv"), "b": b, "folds": folds, "b_verdict": b_verdict(b)}
    if (out / "d_short_history.csv").exists():
        d = pd.read_csv(out / "d_short_history.csv", dtype={"history": str})
        ctx.update(c=pd.read_csv(out / "c_small_hospital.csv"), d=d,
                   fallback=pd.read_csv(out / "d_fallback_lines.csv"))
    if (out / "d2_provisional_lines.csv").exists():
        ctx.update(d2=pd.read_csv(out / "d2_provisional_lines.csv"), d2_avail=pd.read_csv(out / "d2_lines.csv"))
    ctx["summary"] = build_summary(ctx)
    if "recommendation" in ctx:
        card["metrics"]["recommended_minimum_history"] = ctx["recommendation"]
        card_path.write_text(json.dumps(card, indent=2, default=str))
    write_report(ctx)
    print("\n".join(f"  {i + 1}. {s}" for i, s in enumerate(ctx["summary"])))
    if "recommendation" in ctx:
        print("  Recommended minimum history:", ctx["recommendation"].replace("**", ""))
    return ctx


# ---------------------------------------------------------------- main

def main(quick=False):
    C.PHASE1_DIR.mkdir(parents=True, exist_ok=True)
    out = C.PHASE1_DIR
    log("0/6 building the state dataset (lines -> bands -> location-free features)...")
    df, nat, frame = build_state_frame()
    data, excluded = modelling_rows(frame)
    lf_only = frame.dropna(subset=FEATS + ["label"])
    log(f"    modelling rows: {len(data):,} (location-free rows alone would be "
        f"{len(lf_only[~lf_only['season'].isin(excluded)]):,}) | excluded seasons: {excluded}")

    log("1/6 rolling validation: choosing hyperparameters (never on the test set)...")
    rolling, means, best = tune(data)
    rolling.to_csv(out / "rolling_tuning.csv", index=False)
    family, original, selection = select_family(rolling, best)
    log(f"    chosen family: {family} (original rule would pick {original}); "
        f"settings: { {h: best[h][family] for h in best} }")
    ctx = {"quick": quick, "family": family, "original_family": original, "selection": selection,
           "best": best, "means": means, "rolling": rolling}

    log("A/6 locked test, all states...")
    a = experiment_a(data, best)
    a.to_csv(out / "a_locked_test.csv", index=False)
    print(a[["horizon", "model", "macro_F1", "High_recall", "turns_caught", "turns_total", "false_alarms"]].to_string(index=False))
    ctx["a"] = a

    log("B/6 leave-states-out...")
    folds = state_folds(data["state"].unique())
    pd.DataFrame([{"fold": k, "state": s} for k, f in enumerate(folds) for s in f]).to_csv(out / "b_folds.csv", index=False)
    b, fold_models = experiment_b(data, best, family, folds)
    b.to_csv(out / "b_leave_states_out.csv", index=False)
    ctx.update(b=b, folds=folds, b_verdict=b_verdict(b))
    print(summarise_folds(b, ["horizon", "model"]).iloc[:, :4].to_string(index=False))

    if any(c for _, _, c in ctx["b_verdict"].values()):
        ctx["stopped"] = ("The location-free model is CLEARLY BELOW persistence on held-out states "
                          f"({ctx['b_verdict']}). As agreed, Phase 1 stopped here before C, D and the final model.")
        write_report(ctx)
        log("STOPPED: " + ctx["stopped"])
        return ctx

    true_targets = frame[["state", "yw"] + [f"target_h{h}" for h in C.HORIZONS]].rename(
        columns={f"target_h{h}": f"true_target_h{h}" for h in C.HORIZONS})
    if not quick:
        log("C/6 small-hospital noise test (3 sizes x 5 seeds)...")
        c = experiment_c(df, nat, true_targets, fold_models, folds)
        c.to_csv(out / "c_small_hospital.csv", index=False)
        ctx["c"] = c
        log("D/6 short-history test (4 histories x 3 levels x 5 seeds)...")
        d, fallback = experiment_d(df, nat, true_targets, fold_models, folds)
        d.to_csv(out / "d_short_history.csv", index=False)
        fallback.to_csv(out / "d_fallback_lines.csv", index=False)
        ctx.update(d=d, fallback=fallback)
    else:
        log("C and D skipped (--quick)")

    ctx["summary"] = build_summary(ctx)
    log("6/6 training the final location-free model on all complete seasons of all states...")
    metrics = {"A_locked_test": a.to_dict(orient="records"),
               "B_leave_states_out": summarise_folds(b, ["horizon", "model"]).to_dict(orient="records")}
    if "c" in ctx:
        metrics["C_small_hospital"] = summarise_folds(ctx["c"], ["horizon", "size", "model"]).to_dict(orient="records")
        metrics["D_short_history"] = summarise_folds(ctx["d"], ["horizon", "history", "scale", "model"]).to_dict(orient="records")
        metrics["recommended_minimum_history"] = ctx.get("recommendation")
    train_final(data, best, family, excluded, metrics, ctx["original_family"], ctx["selection"])
    write_report(ctx)
    log("done: reports/phase1_results.md, data/processed/phase1/, models/flu/")
    print("\n".join(f"  {i + 1}. {s}" for i, s in enumerate(ctx["summary"])))
    return ctx


if __name__ == "__main__":
    import sys
    if "--report" in sys.argv:
        report_only()
    elif "--d2" in sys.argv:
        run_d2()
    else:
        main(quick="--quick" in sys.argv)
