"""Step 2: turn %ILI into Low / Medium / High.
(Notebook Cell 1, sections 4-5.)

For every state and every season, two lines are computed from PAST seasons only:
  - epidemic line (CDC-style): mean + 2 SD of %ILI in non-flu weeks of the previous 3 usable seasons
  - High line (MEM/WHO-style): 40th percentile of a normal curve fitted to log(peaks) of the previous 5 seasons,
                               and at least 1.25 x the epidemic line
Low < epidemic line <= Medium < High line <= High
"""
import numpy as np
import pandas as pd
from scipy.stats import norm

from . import config as C


def thresholds_for(d, s):
    """Epidemic and High line for ONE state (rows d) and ONE season s, using only seasons before s."""
    seasons = sorted(d["season"].unique())
    past_high = [x for x in seasons if x != C.COVID_SEASON and x < s][-C.HIGH_SEASONS:]
    past_epi = [x for x in seasons if x not in C.EPI_EXCLUDE and x < s][-C.EPI_SEASONS:]
    if len(past_epi) < C.EPI_SEASONS:
        return np.nan, np.nan

    cs, w_from, w_to = C.COVID_WEEKS
    covid = (d["season"] == cs) & d["week"].between(w_from, w_to)
    quiet = d[d["season"].isin(past_epi) & d["nonflu"] & ~covid]["ili"].dropna()
    epi = quiet.mean() + C.EPI_SD * quiet.std() if len(quiet) >= C.MIN_QUIET_WEEKS else np.nan

    peaks = d[d["season"].isin(past_high)].groupby("season")["ili"].max().dropna()
    peaks = peaks[peaks > 0]
    if len(peaks) >= C.MIN_PEAKS:
        lp = np.log(peaks)
        high = np.exp(lp.mean() + norm.ppf(C.HIGH_PERCENTILE) * lp.std())
    else:
        high = np.nan

    if pd.notna(epi) and pd.notna(high):
        high = max(high, C.SAFETY_FACTOR * epi)
    return epi, high


def compute_thresholds(df):
    """One row per state-season with epi_thr and high_thr."""
    rows = []
    for state, d in df.groupby("state"):
        for s in sorted(df["season"].unique()):
            epi, high = thresholds_for(d, s)
            rows.append({"state": state, "season": s, "epi_thr": epi, "high_thr": high})
    return pd.DataFrame(rows)


def add_labels(df):
    """Attach the two lines and the band of each week."""
    df = df.merge(compute_thresholds(df), on=["state", "season"], how="left")
    df["label"] = np.select([df["ili"] >= df["high_thr"], df["ili"] >= df["epi_thr"]],
                            ["High", "Medium"], default="Low").astype(object)
    unknown = df["ili"].isna() | df["epi_thr"].isna() | df["high_thr"].isna()
    df.loc[unknown, "label"] = np.nan
    return df
