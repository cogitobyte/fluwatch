"""Phase 1, step 3: LOCATION-FREE features.

Idea: judge every location against ITS OWN history. Instead of "%ILI is 4.2" (which means
different things in Texas and in a small clinic), we use

    rel = signal / epi_thr        1.0 means "exactly at this location's own epidemic line"

so the same model can be used for a hospital it has never seen.

Not allowed (checked by leakage test D): the state name or one-hot, absolute signal levels or
absolute lags, or anything else that identifies the location.

Every feature uses only this week or earlier, computed separately for each location
(`group` = the column that names the location: "state" for states, "hospital" for hospitals).
"""
import numpy as np
import pandas as pd

from .profiles import FLU

REL_FEATURES = [
    "rel", "rel_lag1", "rel_lag2", "rel_lag3", "rel_lag4",     # level vs own epidemic line, now + 4 past weeks
    "rel_high",                                                # level vs own High line
    "rel_diff1", "rel_diff2",                                  # rising / falling (relative units)
    "pct_change1",                                             # week-on-week growth
    "rel_roll3_mean", "rel_roll3_max", "rel_roll4_std",        # recent average / max / wobble
    "line_gap",                                                # how sharp this location's seasons usually are
    "label_now",                                               # current band (0 Low, 1 Medium, 2 High)
    "week_of_season", "woy_sin", "woy_cos",                    # time of year
]


def allowed_features(profile=FLU):
    """The full, fixed list of model inputs. Leakage test D asserts the model sees exactly these."""
    return REL_FEATURES + list(profile.context_features)


def national_context(df):
    """National picture per week, from ALL states: mean %ILI and lab positivity, and their weekly change.
    These are published by CDC every week, so a hospital can use them too."""
    nat = (df.groupby("yw").agg(nat_ili=("ili", "mean"), nat_pct_pos=("nat_pct_pos", "first"))
             .sort_index().reset_index())
    nat["nat_ili_diff1"] = nat["nat_ili"].diff()
    nat["nat_pct_pos_diff1"] = nat["nat_pct_pos"].diff()
    return nat


def build_relative_features(d, nat, group="state", profile=FLU):
    """Add the location-free features.

    d   : weekly rows with group, yw, week, week_of_season, signal, epi_thr, high_thr, label
    nat : output of national_context()
    """
    d = d.sort_values([group, "yw"]).reset_index(drop=True).copy()
    g = d.groupby(group)["signal"]
    epi, high = d["epi_thr"], d["high_thr"]

    d["rel"] = d["signal"] / epi
    lag1 = g.shift(1)
    for k in [1, 2, 3, 4]:
        # past weeks are divided by THIS week's epidemic line, so all five values are on one scale
        # (and rel_diff1 is a pure change in the signal, not a change of line at a season boundary)
        d[f"rel_lag{k}"] = (lag1 if k == 1 else g.shift(k)) / epi
    d["rel_high"] = d["signal"] / high
    d["rel_diff1"] = d["rel"] - d["rel_lag1"]
    d["rel_diff2"] = d["rel"] - d["rel_lag2"]

    # growth: 0 if last week was 0 (e.g. a quiet week in a small clinic), clipped so one odd week can't dominate
    growth = np.where(lag1 > 0, d["signal"] / lag1.where(lag1 > 0) - 1, 0.0)
    d["pct_change1"] = pd.Series(growth, index=d.index).where(lag1.notna() & d["signal"].notna()).clip(-1, 3)

    d["rel_roll3_mean"] = g.transform(lambda s: s.rolling(3).mean()) / epi
    d["rel_roll3_max"] = g.transform(lambda s: s.rolling(3).max()) / epi
    d["rel_roll4_std"] = g.transform(lambda s: s.rolling(4).std()) / epi
    d["line_gap"] = high / epi
    d["label_now"] = d["label"].map({"Low": 0, "Medium": 1, "High": 2})

    d["woy_sin"] = np.sin(2 * np.pi * d["week"] / 52)
    d["woy_cos"] = np.cos(2 * np.pi * d["week"] / 52)

    ctx = list(profile.context_features)                       # always taken from the national table
    d = d.drop(columns=[c for c in ctx if c in d.columns]).merge(nat[["yw"] + ctx], on="yw", how="left")
    d[REL_FEATURES] = d[REL_FEATURES].replace([np.inf, -np.inf], np.nan)   # a zero line would give inf
    return d


def add_relative_targets(d, group="state", profile=FLU):
    """Answers: the band h weeks ahead IN THE SAME LOCATION, the season it falls in (for the purge),
    and a seasonal-naive guess (same week one year earlier)."""
    d = d.sort_values([group, "yw"]).reset_index(drop=True)
    by = d.groupby(group)
    for h in profile.horizons:
        d[f"target_h{h}"] = by["label"].shift(-h)
        d[f"target_season_h{h}"] = by["season"].shift(-h)
        d[f"snaive_h{h}"] = by["label"].shift(52 - h)
    return d
