"""Step 4: build the dataset, evaluate honestly, and save the model.
(Notebook Cells 3-4, plus saving the model = "model registry".)

Outputs:
  data/processed/labelled.csv          every state-week with lines and band (for the dashboard)
  data/processed/rolling_results.csv   season-by-season validation of all models
  data/processed/final_test_results.csv
  data/processed/test_predictions.csv  model's past predictions vs reality (dashboard "track record")
  models/model_h1.joblib, model_h2.joblib   final models trained on ALL complete seasons
  models/model_card.json               what the model is, how it was trained, how well it did
"""
import json
from datetime import date

import joblib
import pandas as pd
import sklearn

from . import config as C
from .features import add_targets, build_features
from .labels import add_labels
from .load import audit, load_all
from .models import BEST_MODEL, make_models, score, train_rows


def build_dataset(verbose=True):
    df = load_all()
    if verbose:
        print("Data audit:", json.dumps(audit(df), indent=1, default=str))
    df = add_labels(df)
    feat = add_targets(build_features(df))
    C.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(C.PROCESSED_DIR / "labelled.csv", index=False)
    return feat


def current_season(feat):
    """The season containing the latest reported week. It is incomplete until week 39."""
    latest = feat.dropna(subset=["ili"]).sort_values("yw").iloc[-1]
    return latest["season"] if int(latest["week"]) != 39 else None


def modelling_rows(feat):
    excluded = C.EXCLUDE_FROM_MODELLING + [s for s in [current_season(feat)] if s]
    data = feat.dropna(subset=C.FEATURE_COLS + ["label"])
    return data[~data["season"].isin(excluded)].copy(), excluded


def rolling_evaluation(data):
    rows = []
    for h in C.HORIZONS:
        target = f"target_h{h}"
        d = data.dropna(subset=[target])
        for s in C.ROLLING_SEASONS:
            train, test = train_rows(d, h, s), d[d["season"] == s]
            rows.append({"horizon": h, "season": s, "model": "Persistence",
                         **score(test[target], test["label"], test["label"])})
            rows.append({"horizon": h, "season": s, "model": "Seasonal naive",
                         **score(test[target], test[f"snaive_h{h}"].fillna("Low"), test["label"])})
            for name, model in make_models().items():
                model.fit(train[C.FEATURE_COLS + C.CAT_COLS], train[target])
                rows.append({"horizon": h, "season": s, "model": name,
                             **score(test[target], model.predict(test[C.FEATURE_COLS + C.CAT_COLS]), test["label"])})
        print(f"  rolling evaluation done: {h}-week ahead")
    return pd.DataFrame(rows)


def final_test(data):
    rows, preds = [], []
    X = C.FEATURE_COLS + C.CAT_COLS
    for h in C.HORIZONS:
        target = f"target_h{h}"
        d = data.dropna(subset=[target])
        train, test = train_rows(d, h, C.FINAL_TEST[0]), d[d["season"].isin(C.FINAL_TEST)].copy()
        rows.append({"horizon": h, "model": "Persistence", **score(test[target], test["label"], test["label"])})
        rows.append({"horizon": h, "model": "Seasonal naive",
                     **score(test[target], test[f"snaive_h{h}"].fillna("Low"), test["label"])})
        for name, model in make_models().items():
            model.fit(train[X], train[target])
            pred = model.predict(test[X])
            rows.append({"horizon": h, "model": name, **score(test[target], pred, test["label"])})
            if name == BEST_MODEL:
                proba = pd.DataFrame(model.predict_proba(test[X]), columns=model.classes_, index=test.index)
                preds.append(pd.DataFrame({
                    "state": test["state"], "season": test["season"], "year": test["year"], "week": test["week"],
                    "date": test["date"], "horizon": h, "ili": test["ili"], "label_now": test["label"],
                    "actual": test[target], "predicted": pred, "p_high": proba["High"].round(3),
                }))
    return pd.DataFrame(rows), pd.concat(preds, ignore_index=True)


def train_and_save(data, final_results, excluded):
    """Train the deployed model on ALL complete seasons and record a model card."""
    X = C.FEATURE_COLS + C.CAT_COLS
    C.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    seasons = {}
    for h in C.HORIZONS:
        d = data.dropna(subset=[f"target_h{h}"])
        model = make_models()[BEST_MODEL].fit(d[X], d[f"target_h{h}"])
        joblib.dump(model, C.MODEL_DIR / f"model_h{h}.joblib")
        seasons[h] = f"{d['season'].min()} to {d['season'].max()} ({len(d):,} rows)"

    card = {
        "name": "Flu activity band classifier",
        "version": date.today().isoformat(),
        "model": BEST_MODEL,
        "predicts": "Next week's (h=1) and the week after's (h=2) flu-activity band per US state: Low / Medium / High",
        "intended_use": "Educational surveillance prototype. NOT for diagnosis, NOT a pandemic forecast.",
        "training_data": {f"h{h}": s for h, s in seasons.items()},
        "excluded_seasons": excluded,
        "features": C.FEATURE_COLS + C.CAT_COLS,
        "labelling_rule": {k: getattr(C, k) for k in ["NONFLU_SHARE", "EPI_SEASONS", "EPI_SD", "HIGH_SEASONS",
                                                       "HIGH_PERCENTILE", "SAFETY_FACTOR"]},
        "final_test": {"seasons": C.FINAL_TEST,
                       "results": final_results.to_dict(orient="records")},
        "known_limitations": [
            "%ILI includes non-flu viruses (COVID, RSV), which can cause false alerts",
            "CDC revises recent weeks; training used final revised values",
            "Small territories (e.g. Virgin Islands) have very few reporting clinics",
            "Thresholds (40th percentile, 1.25 factor) are design choices",
        ],
        "sklearn_version": sklearn.__version__,
    }
    (C.MODEL_DIR / "model_card.json").write_text(json.dumps(card, indent=2, default=str))
    return card


def main(skip_rolling=False):
    print("1/4 Building dataset (load -> labels -> features)...")
    feat = build_dataset()
    data, excluded = modelling_rows(feat)
    print(f"    modelling rows: {len(data):,} | excluded seasons: {excluded}")

    if not skip_rolling:
        print("2/4 Rolling (walk-forward) validation...")
        res = rolling_evaluation(data)
        res.to_csv(C.PROCESSED_DIR / "rolling_results.csv", index=False)
        summary = res[res["horizon"] == 1].groupby("model")[["macro_F1", "High_recall"]].mean().round(3)
        print(summary.to_string())
    else:
        print("2/4 Rolling validation skipped (--quick)")

    print("3/4 Final locked test (train <= 2022-23, test 2023-24 to 2025-26)...")
    final, test_preds = final_test(data)
    final.to_csv(C.PROCESSED_DIR / "final_test_results.csv", index=False)
    test_preds.to_csv(C.PROCESSED_DIR / "test_predictions.csv", index=False)
    print(final[final["horizon"] == 1].drop(columns="horizon").to_string(index=False))

    print("4/4 Training the deployed model on all complete seasons and saving it...")
    card = train_and_save(data, final, excluded)
    print(f"    saved models/model_h1.joblib, model_h2.joblib and model_card.json (version {card['version']})")


if __name__ == "__main__":
    main()
