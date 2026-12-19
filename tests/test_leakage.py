"""Leakage tests A and B from the research notebook, as automatic checks.

Run:  python -m pytest tests/      or      python -m tests.test_leakage
"""
import numpy as np

from src import config as C
from src.features import build_features
from src.labels import add_labels, thresholds_for
from src.load import load_all

_DF = None


def _labelled():
    global _DF
    if _DF is None:
        _DF = add_labels(load_all())
    return _DF


def test_features_do_not_use_the_future():
    """Test A: make the next 3 weeks 10x bigger; this week's features must not change."""
    df = _labelled().sort_values(["state", "yw"]).reset_index(drop=True)
    base = build_features(df)
    for yw in [201610, 201850, 202310, 202502]:
        row = df.index[(df["state"] == "Minnesota") & (df["yw"] == yw)][0]
        fake = df.copy()
        fake.loc[row + 1: row + 3, "ili"] *= 10
        fake_feat = build_features(fake)
        assert np.allclose(base.loc[row, C.FEATURE_COLS].astype(float),
                           fake_feat.loc[row, C.FEATURE_COLS].astype(float), equal_nan=True), f"LEAK at {yw}"


def test_thresholds_use_past_seasons_only():
    """Test B: delete season s and everything after; season s's lines must not change."""
    df = _labelled()
    for state in ["Minnesota", "Florida", "Texas", "New York City"]:
        d = df[df["state"] == state]
        for s in ["2015-16", "2018-19", "2022-23", "2024-25"]:
            epi, high = thresholds_for(d[d["season"] < s], s)
            saved = d[d["season"] == s][["epi_thr", "high_thr"]].iloc[0].values.astype(float)
            assert np.allclose([epi, high], saved, equal_nan=True), f"LEAK: {state} {s}"


if __name__ == "__main__":
    test_features_do_not_use_the_future(); print("Test A (features use only the past): PASS")
    test_thresholds_use_past_seasons_only(); print("Test B (thresholds use only past seasons): PASS")
