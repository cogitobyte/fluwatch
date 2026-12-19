"""Step 3: features (what is known THIS week) and targets (the band 1 or 2 weeks AHEAD).
(Notebook Cell 2.)

Rule: every feature uses only this week or earlier, computed separately for each state.
"""
import numpy as np

from . import config as C


def build_features(d):
    d = d.sort_values(["state", "yw"]).reset_index(drop=True).copy()
    g = d.groupby("state")["ili"]

    for k in [1, 2, 3, 4]:                                   # lag features
        d[f"ili_lag{k}"] = g.shift(k)
    d["ili_diff1"] = d["ili"] - d["ili_lag1"]                # momentum
    d["ili_diff2"] = d["ili"] - d["ili_lag2"]
    d["ili_roll3_mean"] = g.transform(lambda s: s.rolling(3).mean())   # rolling statistics
    d["ili_roll3_max"] = g.transform(lambda s: s.rolling(3).max())
    d["ili_roll4_std"] = g.transform(lambda s: s.rolling(4).std())

    d["ratio_to_epi"] = d["ili"] / d["epi_thr"]              # closeness to the lines
    d["ratio_to_high"] = d["ili"] / d["high_thr"]
    d["label_now"] = d["label"].map({"Low": 0, "Medium": 1, "High": 2})

    d["woy_sin"] = np.sin(2 * np.pi * d["week"] / 52)         # time of year on a circle
    d["woy_cos"] = np.cos(2 * np.pi * d["week"] / 52)

    d["nat_ili"] = d.groupby("yw")["ili"].transform("mean")   # national picture
    d["nat_ili_diff1"] = d.groupby("state")["nat_ili"].diff()
    d["nat_pct_pos_diff1"] = d.groupby("state")["nat_pct_pos"].diff()
    return d


def add_targets(d):
    """Answer columns: band h weeks ahead, the season it falls in, and a seasonal-naive guess."""
    by_state = d.groupby("state")
    for h in C.HORIZONS:
        d[f"target_h{h}"] = by_state["label"].shift(-h)
        d[f"target_season_h{h}"] = by_state["season"].shift(-h)   # used to stop boundary leakage
        d[f"snaive_h{h}"] = by_state["label"].shift(52 - h)       # same week one year earlier
    return d
