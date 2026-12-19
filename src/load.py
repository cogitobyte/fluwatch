"""Step 1: load the raw CDC files, clean them, and run data-quality checks.
(Notebook Cell 1, sections 1-3.)
"""
import numpy as np
import pandas as pd

from . import config as C


def season_name(year, week, start_week=C.PROFILE.season_start_week):
    """Week 40 onwards belongs to the season that starts that year, e.g. 2023 week 45 -> '2023-24'."""
    start = np.where(week >= start_week, year, year - 1)
    return [f"{y}-{str(y + 1)[-2:]}" for y in start]


def load_ili(path=C.ILI_FILE):
    """ILINet: one row per state per week. 'X' in the file means missing."""
    ili = pd.read_csv(path, skiprows=1, na_values="X")
    ili = ili.rename(columns={
        "REGION": "state", "YEAR": "year", "WEEK": "week",
        "%UNWEIGHTED ILI": "ili", "NUM. OF PROVIDERS": "providers", "TOTAL PATIENTS": "patients",
        "ILITOTAL": "ili_visits",     # raw flu-like visit count: needed to simulate a hospital (Phase 1)
    })[["state", "year", "week", "ili", "providers", "patients", "ili_visits"]]
    ili["season"] = season_name(ili["year"], ili["week"])
    ili["yw"] = ili["year"] * 100 + ili["week"]                     # sortable year-week
    ili["date"] = pd.to_datetime(ili["year"].astype(str) + "-01-01") + pd.to_timedelta((ili["week"] - 1) * 7, unit="D")
    ili = ili.sort_values(["state", "yw"]).reset_index(drop=True)
    ili["week_of_season"] = ili.groupby(["state", "season"]).cumcount()
    return ili


def load_national_lab(old_path=C.LAB_OLD_FILE, new_path=C.LAB_NEW_FILE):
    """Lab files -> one row per week with national flu test positivity and a 'non-flu week' flag."""
    cols = {"REGION": "state", "YEAR": "year", "WEEK": "week",
            "TOTAL SPECIMENS": "tests", "PERCENT POSITIVE": "pct_pos"}
    old = pd.read_csv(old_path, skiprows=1, na_values="X")
    new = pd.read_csv(new_path, skiprows=1, na_values="X")
    lab = pd.concat([old.rename(columns=cols)[list(cols.values())],
                     new.rename(columns=cols)[list(cols.values())]], ignore_index=True)
    lab["positives"] = lab["tests"] * lab["pct_pos"] / 100
    lab["season"] = season_name(lab["year"], lab["week"])

    nat = lab.groupby(["season", "year", "week"])[["positives", "tests"]].sum().reset_index()
    nat["nat_pct_pos"] = 100 * nat["positives"] / nat["tests"]
    nat = nat.sort_values(["year", "week"]).reset_index(drop=True)

    nat["nonflu"] = flag_quiet_weeks(nat)
    return nat[["year", "week", "nonflu", "nat_pct_pos"]]


def flag_quiet_weeks(nat, profile=C.PROFILE):
    """Quiet ("non-flu") weeks from NATIONAL lab counts, the CDC-style rule from the disease profile:
    a week with < 2% of its season's flu-positive tests, in a run of 2+ such weeks.

    nat: one row per week, sorted in time, with columns season and positives.
    Shared by the state pipeline and src/national.py (hospitals), so both use the same definition.
    """
    season_total = nat.groupby("season")["positives"].transform("sum")
    low_flu = nat["positives"] < profile.nonflu_share * season_total
    # give every unbroken run of equal low_flu values (inside one season) an id, then measure its length
    new_run = (low_flu != low_flu.shift()) | (nat["season"] != nat["season"].shift())
    run_len = low_flu.groupby(new_run.cumsum()).transform("size")
    return low_flu & (run_len >= profile.min_quiet_run)


def load_all():
    """ILINet + national lab info merged on year/week."""
    df = load_ili().merge(load_national_lab(), on=["year", "week"], how="left")
    df["nonflu"] = df["nonflu"].fillna(False).astype(bool)
    return df


def audit(df):
    """Quick data-quality report. Returns a dict so it can be printed or saved."""
    miss = df.groupby("state")["ili"].apply(lambda s: round(100 * s.isna().mean(), 1))
    return {
        "rows": len(df),
        "locations": df["state"].nunique(),
        "seasons": f"{df['season'].min()} to {df['season'].max()} ({df['season'].nunique()})",
        "duplicate_state_weeks": int(df.duplicated(["state", "yw"]).sum()),
        "missing_ili_pct": round(100 * df["ili"].isna().mean(), 1),
        "locations_with_missing": miss[miss > 0].sort_values(ascending=False).to_dict(),
        "ili_range": (round(float(df["ili"].min()), 2), round(float(df["ili"].max()), 2)),
        "zero_ili_weeks": int((df["ili"] == 0).sum()),
        "latest_week": int(df.dropna(subset=["ili"])["yw"].max()),
    }
