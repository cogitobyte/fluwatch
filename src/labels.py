"""Step 2: turn the weekly signal (%ILI) into Low / Medium / High.
(Notebook Cell 1, sections 4-5.)

For every location and every season, two lines are computed from PAST seasons only:
  - epidemic line (CDC-style): mean + 2 SD of the signal in non-flu weeks of the previous 3 usable seasons
  - High line (MEM/WHO-style): 40th percentile of a normal curve fitted to log(peaks) of the previous 5 seasons,
                               and at least 1.25 x the epidemic line
Low < epidemic line <= Medium < High line <= High

`compute_lines` works on ONE location's weekly series (a US state or a hospital), so states and
hospitals share exactly the same implementation. All numbers come from the disease profile.
"""
import numpy as np
import pandas as pd
from scipy.stats import norm

from .profiles import FLU


def _lines_for_season(d, quiet, s, profile):
    """Epidemic and High line for ONE location (rows d) and ONE season s, using only seasons before s.

    d needs columns season, week, signal. quiet is a True/False Series (same index): "non-flu week".
    Returns (epi, high, reason). A line that cannot be computed is NaN and `reason` says why.
    """
    seasons = sorted(d["season"].unique())
    past_high = [x for x in seasons if x not in profile.peak_exclude and x < s][-profile.high_seasons:]
    past_epi = [x for x in seasons if x not in profile.epi_exclude and x < s][-profile.epi_seasons:]
    if len(past_epi) < profile.epi_seasons:
        return np.nan, np.nan, f"fewer than {profile.epi_seasons} past usable seasons"

    reasons = []
    cs, w_from, w_to = profile.quiet_exclude_weeks
    excluded_weeks = (d["season"] == cs) & d["week"].between(w_from, w_to)
    quiet_values = d[d["season"].isin(past_epi) & quiet & ~excluded_weeks]["signal"].dropna()
    if len(quiet_values) >= profile.min_quiet_weeks:
        epi = quiet_values.mean() + profile.epi_sd * quiet_values.std()
    else:
        epi = np.nan
        reasons.append(f"fewer than {profile.min_quiet_weeks} quiet weeks")

    peaks = d[d["season"].isin(past_high)].groupby("season")["signal"].max().dropna()
    peaks = peaks[peaks > 0]
    if len(peaks) >= profile.min_peaks:
        lp = np.log(peaks)
        high = np.exp(lp.mean() + norm.ppf(profile.high_percentile) * lp.std())
    else:
        high = np.nan
        reasons.append(f"fewer than {profile.min_peaks} past peaks")

    if pd.notna(epi) and pd.notna(high):
        high = max(high, profile.safety_factor * epi)      # H = max(H, 1.25 x E)
    return epi, high, "; ".join(reasons) or None


def compute_lines(series_df, quiet_flags, profile=FLU, seasons=None):
    """Lines for one location's weekly series.

    series_df   : rows of ONE location, with columns season, week, signal (date optional)
    quiet_flags : True/False per row (same index as series_df): is this a non-flu week nationally?
    seasons     : which seasons to compute lines for (default: every season in series_df)

    Returns one row per season: season, epi_thr, high_thr, reason.
    Lines for season s only ever look at rows of seasons BEFORE s.
    If a line can't be computed (not enough history), it is NaN and `reason` explains why,
    e.g. "fewer than 3 past peaks". Phase 2 will use that to fall back to the state's lines.
    """
    quiet = pd.Series(quiet_flags, index=series_df.index).fillna(False).astype(bool)
    if seasons is None:
        seasons = sorted(series_df["season"].unique())
    rows = []
    for s in seasons:
        epi, high, reason = _lines_for_season(series_df, quiet, s, profile)
        rows.append({"season": s, "epi_thr": epi, "high_thr": high, "reason": reason})
    return pd.DataFrame(rows)


def provisional_lines(series_df, quiet_flags, s, profile=FLU):
    """PROVISIONAL lines for season s, for a location with too little history for the full rule.

    Epidemic line E = mean + 2 SD of the signal over ALL the location's quiet weeks from seasons before s
                      (same quiet-week definition and exclusions as the full rule; at least 12 weeks
                      instead of 20, and no "3 seasons" requirement).
    High line     H = E x the typical line gap (median High/epidemic ratio in the training data),
                      and at least 1.25 x E. The location's own 1-2 peaks are NOT used (too few to trust).

    Returns (epi, high, reason, n_quiet_weeks).
    """
    quiet = pd.Series(quiet_flags, index=series_df.index).fillna(False).astype(bool)
    cs, w_from, w_to = profile.quiet_exclude_weeks
    excluded_weeks = (series_df["season"] == cs) & series_df["week"].between(w_from, w_to)
    usable = (series_df["season"] < s) & ~series_df["season"].isin(profile.epi_exclude)
    values = series_df[usable & quiet & ~excluded_weeks]["signal"].dropna()
    if len(values) < profile.provisional_min_quiet_weeks:
        return np.nan, np.nan, (f"only {len(values)} quiet weeks before this season "
                                f"(need {profile.provisional_min_quiet_weeks})"), len(values)
    epi = values.mean() + profile.epi_sd * values.std()
    high = max(epi * profile.typical_line_gap, profile.safety_factor * epi)
    return epi, high, None, len(values)


def thresholds_for(d, s, profile=FLU):
    """Old interface (state rows with 'ili' and 'nonflu' columns), kept for the notebook and tests."""
    series = d.assign(signal=d["ili"])
    epi, high, _ = _lines_for_season(series, series["nonflu"].astype(bool), s, profile)
    return epi, high


def compute_thresholds(df, profile=FLU):
    """State pipeline: one row per state-season with epi_thr and high_thr.
    It calls compute_lines for each state, i.e. the same code a hospital will use."""
    all_seasons = sorted(df["season"].unique())
    parts = []
    for state, d in df.groupby("state"):
        series = d.assign(signal=d["ili"])                 # for states, the signal is CDC's unweighted %ILI
        lines = compute_lines(series, d["nonflu"], profile, seasons=all_seasons)
        parts.append(lines.assign(state=state))
    return pd.concat(parts, ignore_index=True)[["state", "season", "epi_thr", "high_thr"]]


def band(signal, epi_thr, high_thr):
    """Low / Medium / High for each week; unknown (NaN) when the signal or a line is missing."""
    lab = pd.Series(np.select([signal >= high_thr, signal >= epi_thr], ["High", "Medium"],
                              default="Low"), index=signal.index).astype(object)
    lab[signal.isna() | epi_thr.isna() | high_thr.isna()] = np.nan
    return lab


def add_labels(df, profile=FLU):
    """Attach the two lines and the band of each week."""
    df = df.merge(compute_thresholds(df, profile), on=["state", "season"], how="left")
    df["label"] = band(df["ili"], df["epi_thr"], df["high_thr"])
    return df
