"""Leakage tests, as automatic checks.

  A  tampering with FUTURE signal values doesn't change features at time t     (old + location-free features)
  B  deleting FUTURE seasons doesn't change a season's lines                   (states + a simulated hospital)
  C  leave-states-out: no row of a held-out state is in that fold's training data
  D  the location-free feature matrix has no state identifiers and no absolute signal columns

Run:  python run.py test      or      python -m tests.test_leakage
"""
import numpy as np

from src import config as C
from src import phase1 as P1
from src.features import build_features
from src.features_relative import allowed_features, build_relative_features, national_context
from src.labels import add_labels, compute_lines, thresholds_for
from src.load import load_all
from src.simulate import thin_to_hospital

_CACHE = {}


def _labelled():
    if "df" not in _CACHE:
        _CACHE["df"] = add_labels(load_all())
    return _CACHE["df"]


def _state_frame():
    if "frame" not in _CACHE:
        _, _, frame = P1.build_state_frame()
        _CACHE["frame"] = P1.modelling_rows(frame)[0]
    return _CACHE["frame"]


def _rel_features(df):
    """Full location-free pipeline from labelled state rows: national context -> relative features."""
    return build_relative_features(df.assign(signal=df["ili"]), national_context(df), "state")


def test_features_do_not_use_the_future():
    """Test A (old features): make the next 3 weeks 10x bigger; this week's features must not change."""
    df = _labelled().sort_values(["state", "yw"]).reset_index(drop=True)
    base = build_features(df)
    for yw in [201610, 201850, 202310, 202502]:
        row = df.index[(df["state"] == "Minnesota") & (df["yw"] == yw)][0]
        fake = df.copy()
        fake.loc[row + 1: row + 3, "ili"] *= 10
        fake_feat = build_features(fake)
        assert np.allclose(base.loc[row, C.FEATURE_COLS].astype(float),
                           fake_feat.loc[row, C.FEATURE_COLS].astype(float), equal_nan=True), f"LEAK at {yw}"


def test_relative_features_do_not_use_the_future():
    """Test A (location-free): make the next 3 weeks 10x bigger, RECOMPUTE the lines and bands too,
    and this week's location-free features must not change."""
    raw = load_all().sort_values(["state", "yw"]).reset_index(drop=True)
    feats = allowed_features()
    base = _rel_features(add_labels(raw)).set_index(["state", "yw"])
    for state, yw in [("Minnesota", 201610), ("Texas", 201850), ("Florida", 202310), ("New York City", 202502)]:
        row = raw.index[(raw["state"] == state) & (raw["yw"] == yw)][0]
        fake = raw.copy()
        fake.loc[row + 1: row + 3, "ili"] *= 10
        fake_feat = _rel_features(add_labels(fake)).set_index(["state", "yw"])
        assert np.allclose(base.loc[(state, yw), feats].astype(float),
                           fake_feat.loc[(state, yw), feats].astype(float), equal_nan=True), f"LEAK: {state} {yw}"


def test_thresholds_use_past_seasons_only():
    """Test B (states): delete season s and everything after; season s's lines must not change."""
    df = _labelled()
    for state in ["Minnesota", "Florida", "Texas", "New York City"]:
        d = df[df["state"] == state]
        for s in ["2015-16", "2018-19", "2022-23", "2024-25"]:
            epi, high = thresholds_for(d[d["season"] < s], s)
            saved = d[d["season"] == s][["epi_thr", "high_thr"]].iloc[0].values.astype(float)
            assert np.allclose([epi, high], saved, equal_nan=True), f"LEAK: {state} {s}"


def test_hospital_lines_use_past_seasons_only():
    """Test B (simulated hospital, via compute_lines): deleting future seasons doesn't change lines."""
    df = _labelled()
    hosp = thin_to_hospital(df[df["state"] == "Colorado"], weekly_total=1000, seed=7)
    full = compute_lines(hosp, hosp["nonflu"]).set_index("season")
    for s in ["2016-17", "2019-20", "2023-24", "2025-26"]:
        past = hosp[hosp["season"] < s]
        cut = compute_lines(past, past["nonflu"], seasons=[s]).iloc[0]
        assert np.allclose([cut["epi_thr"], cut["high_thr"]],
                           full.loc[s, ["epi_thr", "high_thr"]].astype(float), equal_nan=True), f"LEAK: hospital {s}"


def test_leave_states_out_has_no_overlap():
    """Test C: in every fold, no row from a held-out state appears in that fold's training data,
    and the test rows come only from held-out states in the locked test seasons."""
    data = _state_frame()
    folds = P1.state_folds(data["state"].unique())
    assert sorted(s for f in folds for s in f) == sorted(data["state"].unique()), "every state held out exactly once"
    for held_out in folds:
        for h in C.HORIZONS:
            train, test = P1.fold_split(data, h, held_out)
            assert not set(train["state"]) & set(held_out), f"LEAK: held-out state in training ({held_out})"
            assert set(test["state"]) <= set(held_out)
            assert set(test["season"]) <= set(C.FINAL_TEST) and (train["season"] < C.FINAL_TEST[0]).all()


FORBIDDEN = {"state", "hospital", "ili", "signal", "patients", "providers", "ili_visits", "hosp_total",
             "hosp_ili_visits", "epi_thr", "high_thr"}


def test_feature_matrix_is_location_free():
    """Test D: the model inputs are EXACTLY the allowed list; none is a location identifier or an
    absolute signal level / lag (no 'ili*' or 'state*' columns, and no column equal to the raw signal)."""
    feats = allowed_features()
    assert P1.FEATS == feats
    bad = [c for c in feats if c in FORBIDDEN or c.startswith(("ili", "state", "sm_", "signal"))]
    assert not bad, f"absolute / identifying columns in the feature list: {bad}"

    data = _state_frame()
    X = data[P1.FEATS]
    assert list(X.columns) == feats and X.select_dtypes(exclude="number").empty, "only numeric, allowed columns"
    for col in X.columns:                                   # no feature is secretly the raw signal or a lag of it
        for raw in ["ili", "sm_ili_lag1", "sm_ili_roll3_mean"]:
            assert not np.allclose(X[col].to_numpy(float), data[raw].to_numpy(float), equal_nan=True), f"{col} == {raw}"

    for h in C.HORIZONS:                                    # the saved final model, if Phase 1 has been run
        path = C.MODEL_DIR / "flu" / f"model_h{h}.joblib"
        if path.exists():
            import joblib
            assert list(joblib.load(path).feature_names_in_) == feats, f"saved model h{h} uses other inputs"


ALL_TESTS = [
    ("A  old features use only the past", test_features_do_not_use_the_future),
    ("A  location-free features use only the past", test_relative_features_do_not_use_the_future),
    ("B  state lines use only past seasons", test_thresholds_use_past_seasons_only),
    ("B  hospital lines use only past seasons", test_hospital_lines_use_past_seasons_only),
    ("C  leave-states-out folds don't overlap", test_leave_states_out_has_no_overlap),
    ("D  feature matrix is location-free", test_feature_matrix_is_location_free),
]

if __name__ == "__main__":
    for name, fn in ALL_TESTS:
        fn()
        print(f"Test {name}: PASS")
