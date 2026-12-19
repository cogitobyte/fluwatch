"""Step 5: inference. Use the SAVED model to predict the latest week's alerts. No retraining.

Output: data/processed/predictions_latest.csv, one row per state:
  latest %ILI, the two lines, current band, predicted band 1 and 2 weeks ahead,
  probability of High, and a plain-language "why" sentence for the dashboard.
"""
import joblib
import numpy as np
import pandas as pd

from . import config as C
from .features import build_features
from .labels import add_labels
from .load import load_all


def missing_rate_alerts(X, max_missing_pct=5.0):
    """Data-quality check from the exam's challenge experiment: flag features with too many gaps."""
    pct = 100 * X[C.FEATURE_COLS].isna().mean()
    return pct[pct > max_missing_pct].round(1).to_dict()


def why_sentence(r):
    """Explain an alert in plain words from the features the model uses."""
    parts = []
    if pd.notna(r["ili_diff1"]) and pd.notna(r["ili_diff2"]):
        if r["ili_diff1"] > 0 and r["ili_diff2"] > 0:
            parts.append("%ILI has risen for 2+ weeks")
        elif r["ili_diff1"] < 0 and r["ili_diff2"] < 0:
            parts.append("%ILI has fallen for 2+ weeks")
        else:
            parts.append("%ILI is roughly flat")
    if pd.notna(r["ratio_to_high"]):
        parts.append(f"it is at {100 * r['ratio_to_high']:.0f}% of the state's High line")
    if pd.notna(r["nat_pct_pos"]):
        parts.append(f"{r['nat_pct_pos']:.0f}% of flu tests nationally are positive")
    return "; ".join(parts) + "."


def main():
    df = add_labels(load_all())
    feat = build_features(df)

    # latest week per state that has a complete feature row
    ready = feat.dropna(subset=C.FEATURE_COLS + ["label"])
    latest = ready.sort_values("yw").groupby("state").tail(1).copy()
    X = latest[C.FEATURE_COLS + C.CAT_COLS]

    alerts = missing_rate_alerts(X)
    if alerts:
        print("DATA-QUALITY WARNING, do not trust these predictions:", alerts)

    out = latest[["state", "year", "week", "date", "ili", "epi_thr", "high_thr", "label"]].rename(
        columns={"label": "band_now"})
    for h in C.HORIZONS:
        model = joblib.load(C.MODEL_DIR / f"model_h{h}.joblib")
        proba = pd.DataFrame(model.predict_proba(X), columns=model.classes_, index=X.index)
        out[f"pred_h{h}"] = model.predict(X)
        out[f"p_high_h{h}"] = proba["High"].round(3)
        if h == 1:
            out["p_low_h1"], out["p_medium_h1"] = proba["Low"].round(3), proba["Medium"].round(3)
    out["why"] = latest.apply(why_sentence, axis=1)

    # states whose newest data is old (e.g. stopped reporting) are flagged, not hidden
    newest = int(feat.dropna(subset=["ili"])["yw"].max())
    out["stale"] = (out["year"] * 100 + out["week"]) < newest
    out = out.sort_values(["p_high_h1"], ascending=False)
    out.to_csv(C.PROCESSED_DIR / "predictions_latest.csv", index=False)

    print(f"Predictions for {len(out)} states, based on week {newest} data")
    print(out[["state", "week", "ili", "band_now", "pred_h1", "p_high_h1", "pred_h2"]].head(10).to_string(index=False))
    print("Saved data/processed/predictions_latest.csv")
    return out


if __name__ == "__main__":
    main()
