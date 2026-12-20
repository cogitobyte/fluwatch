"""Checking a hospital's upload before anything is forecast.

FluWatch accepts WEEKLY TOTALS only:
    week_start (date) | flu_like_visits (whole number >= 0) | total_visits (whole number > 0)

check_upload() reads the file, applies the rules below and returns the cleaned weekly series plus a
DataCheckReport. Anything in `blocking` stops the forecast; `warnings` are shown but don't stop it.

Blocking: unreadable dates or numbers, duplicate weeks, flu-like > total, negative numbers, total = 0,
          patient-level data, fewer than 5 consecutive recent weeks.
Warnings: missing weeks (gaps of <= 2 weeks are filled and marked `imputed`), one-week spike or drop,
          possible incomplete reporting, data older than the country-level data, future dates,
          ignored extra columns, replaced weeks (re-upload).
"""
import io
import re
from dataclasses import asdict, dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from .epiweek import epiweek, season_of, week_of_season, week_start
from .profiles import FLU

REQUIRED = ["week_start", "flu_like_visits", "total_visits"]
# words that suggest PERSONAL data in a column name (matched as whole words: "patient_name" -> patient, name)
PERSONAL_WORDS = {"name", "names", "patient", "patients", "dob", "birth", "mrn", "phone", "mobile", "address",
                  "age", "sex", "gender"}
# harmless identifier columns: ignored if they hold one constant value (one site per file)
ALLOWED_ID_COLUMNS = {"hospital_id", "site_id", "facility_id"}
MIN_RECENT_WEEKS = 5
MAX_FILL_GAP = 2

TOTALS_ONLY = ("FluWatch only accepts weekly totals for the whole hospital: one row per week with the number "
               "of flu-like visits and the number of all visits. Please remove patient-level rows and any "
               "personal details, then upload again.")


@dataclass
class CheckItem:
    code: str
    message: str
    weeks: list = field(default_factory=list)      # affected weeks, as week_start dates (YYYY-MM-DD)


@dataclass
class DataCheckReport:
    blocking: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.blocking

    def block(self, code, message, weeks=()):
        self.blocking.append(CheckItem(code, message, [str(w) for w in weeks]))

    def warn(self, code, message, weeks=()):
        self.warnings.append(CheckItem(code, message, [str(w) for w in weeks]))

    def codes(self):
        return [i.code for i in self.blocking + self.warnings]

    def to_dict(self):
        return {"blocking": [asdict(i) for i in self.blocking], "warnings": [asdict(i) for i in self.warnings]}

    @classmethod
    def from_dict(cls, d):
        return cls([CheckItem(**i) for i in d.get("blocking", [])], [CheckItem(**i) for i in d.get("warnings", [])])

    def lines(self):
        """Plain text, for the command line."""
        out = [f"BLOCKING  {i.message}" + (f"  [weeks: {', '.join(i.weeks[:6])}{' ...' if len(i.weeks) > 6 else ''}]" if i.weeks else "")
               for i in self.blocking]
        out += [f"WARNING   {i.message}" + (f"  [weeks: {', '.join(i.weeks[:6])}{' ...' if len(i.weeks) > 6 else ''}]" if i.weeks else "")
                for i in self.warnings]
        return out or ["All checks passed."]


def _short(weeks, n=4):
    weeks = [str(w) for w in weeks]
    return ", ".join(weeks[:n]) + (f" and {len(weeks) - n} more" if len(weeks) > n else "")


# ---------------------------------------------------------------- reading

def read_table(source, filename=None):
    """CSV or Excel (.xlsx) from a path, bytes or a file-like object -> DataFrame of strings/numbers."""
    name = (filename or getattr(source, "name", None) or str(source)).lower()
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(source)
    return pd.read_csv(source)


def normalise_columns(df):
    df = df.copy()
    df.columns = [re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_") for c in df.columns]
    return df


def _parse_dates(col):
    """ISO dates (YYYY-MM-DD) first; anything else is tried day-first (DD/MM/YYYY), as used in India."""
    iso = pd.to_datetime(col, format="ISO8601", errors="coerce")
    rest = iso.isna() & col.notna()
    if rest.any():
        iso[rest] = pd.to_datetime(col[rest], dayfirst=True, errors="coerce")
    return iso


# ---------------------------------------------------------------- file-level rules

def check_file(raw, report, today=None):
    """Structure and value rules on ONE uploaded file. Returns observed weekly rows (or None if blocked):
    columns week_start, year, week, flu_like_visits, total_visits.

    Every rule runs, so the report lists ALL blocking problems in one pass (not just the first). A rule only
    looks at what it can read: e.g. rows with an unreadable date are left out of the duplicate-week rule, and
    the value rules skip a column that is missing or not numeric. If anything blocks, nothing is returned,
    so nothing is saved or forecast."""
    today = pd.Timestamp(today or date.today()).normalize()
    df = normalise_columns(raw).dropna(how="all")

    # personal data in column names -> the whole file is rejected (the other rules still report)
    personal = [c for c in df.columns if set(c.split("_")) & PERSONAL_WORDS and c not in REQUIRED]
    if personal:
        report.block("patient_level", f"Columns that look like personal data: {', '.join(personal)}. " + TOTALS_ONLY)

    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        report.block("missing_columns", f"Missing column(s): {', '.join(missing)}. The file needs exactly these "
                     "columns: week_start, flu_like_visits, total_visits (see the template).")

    for c in df.columns:
        if c in REQUIRED or c in personal:
            continue
        if c in ALLOWED_ID_COLUMNS:
            if df[c].nunique(dropna=True) > 1:
                report.block("several_sites", f"Column '{c}' has more than one value. Upload one hospital or site "
                             "per file.")
            continue                                                 # one constant id: harmless, ignored
        report.warn("ignored_column", f"Column '{c}' is not used and was ignored.")

    # dates -> epiweeks (rows with an unreadable date get no week)
    df["week_start_iso"] = None
    if "week_start" in df:
        df["week_date"] = _parse_dates(df["week_start"])
        bad = df[df["week_date"].isna()]
        if len(bad):
            report.block("unreadable_dates", f"{len(bad)} row(s) have a week_start that isn't a readable date "
                         f"(e.g. '{bad['week_start'].iloc[0]}'). Use YYYY-MM-DD, for example 2025-01-05.")
        ok = df["week_date"].notna()
        yw = [epiweek(d) for d in df.loc[ok, "week_date"]]
        df.loc[ok, "year"] = [y for y, _ in yw]
        df.loc[ok, "week"] = [w for _, w in yw]
        df.loc[ok, "week_start_iso"] = [week_start(y, w).isoformat() for y, w in yw]

        # many rows for the same week = patient-level (or line-list) data; exactly 2 = a duplicated week
        per_week = df.loc[ok].groupby("week_start_iso").size()
        if (per_week >= 3).any():
            report.block("patient_level", f"Some weeks have many rows (up to {per_week.max()} rows for one week). "
                         + TOTALS_ONLY, per_week[per_week >= 3].index[:20])
        dup = per_week[per_week == 2].index
        if len(dup):
            report.block("duplicate_weeks", f"These weeks appear twice: {_short(dup)}. Keep one row per week.", dup)

    def weeks_of(rows):
        return rows["week_start_iso"].dropna()

    # numbers (a non-numeric cell becomes NaN, and NaN never trips the value rules below)
    numeric = []
    for c in ["flu_like_visits", "total_visits"]:
        if c not in df:
            continue
        num = pd.to_numeric(df[c], errors="coerce")
        if num.isna().any():
            report.block("unreadable_numbers", f"Column '{c}' has empty or non-numeric values.",
                         weeks_of(df[num.isna()]))
        df[c] = num
        numeric.append(c)
    if numeric and (df[numeric].dropna() % 1 != 0).any().any():
        report.warn("not_whole_numbers", "Some visit counts were not whole numbers and were rounded.")
        df[numeric] = df[numeric].round()

    neg = df[(df[numeric] < 0).any(axis=1)] if numeric else df.iloc[0:0]
    if len(neg):
        report.block("negative", "Visit counts can't be negative.", weeks_of(neg))
    if "total_visits" in numeric:
        zero = df[df["total_visits"] == 0]
        if len(zero):
            report.block("zero_total", "Total visits is 0 in some weeks; a week with no visits can't be used. "
                         "Leave the week out instead.", weeks_of(zero))
    if len(numeric) == 2:
        over = df[df["flu_like_visits"] > df["total_visits"]]
        if len(over):
            report.block("flu_above_total", "Flu-like visits are higher than total visits in some weeks.",
                         weeks_of(over))

    if report.blocking:                                              # report everything, save and forecast nothing
        return None

    future = df[df["week_date"] > today]
    if len(future):
        report.warn("future_dates", f"{len(future)} week(s) are in the future and were left out.",
                    future["week_start_iso"])
        df = df[df["week_date"] <= today]

    return (df.rename(columns={"week_start_iso": "week_start_date"})
              [["week_start_date", "year", "week", "flu_like_visits", "total_visits"]]
              .astype({"year": int, "week": int, "flu_like_visits": int, "total_visits": int})
              .sort_values(["year", "week"]))


# ---------------------------------------------------------------- series-level rules

def merge_weeks(existing, new, report):
    """Re-upload / add a week: new values REPLACE old ones for the same week; the replaced weeks are listed."""
    if existing is None or not len(existing):
        return new.reset_index(drop=True)
    if "observed" in existing:                                   # earlier estimates are re-made, never kept
        existing = existing[existing["observed"].astype(bool)]
    keys_new = set(new["week_start_date"])
    replaced = sorted(set(existing["week_start_date"]) & keys_new)
    if replaced:
        report.warn("replaced_weeks", f"{len(replaced)} week(s) were already in your data and were replaced by the "
                    "new values.", replaced)
    keep = existing[~existing["week_start_date"].isin(keys_new)][new.columns]
    return pd.concat([keep, new], ignore_index=True).sort_values(["year", "week"]).reset_index(drop=True)


def complete_series(obs, report, latest_national_yw=None, profile=FLU):
    """Weekly series with every week from the first to the last: short gaps filled (imputed), long gaps left
    empty. Adds signal (%ILI), season, week_of_season, yw. Applies the series-level rules."""
    obs = obs.copy()
    obs["ws"] = pd.to_datetime(obs["week_start_date"])
    full = pd.DataFrame({"ws": pd.date_range(obs["ws"].min(), obs["ws"].max(), freq="7D")})
    s = full.merge(obs, on="ws", how="left")
    s["observed"] = s["flu_like_visits"].notna()
    s["signal"] = profile.signal(s["flu_like_visits"], s["total_visits"])

    # gaps: fill runs of <= 2 missing weeks by straight-line interpolation of %ILI and of total visits
    run_id = (s["observed"] != s["observed"].shift()).cumsum()
    run_len = s.groupby(run_id)["observed"].transform("size")
    gap = ~s["observed"]
    fill = gap & (run_len <= MAX_FILL_GAP)
    long_gap = gap & (run_len > MAX_FILL_GAP)
    if fill.any():
        interp_sig = s["signal"].interpolate(limit_area="inside")
        interp_tot = s["total_visits"].interpolate(limit_area="inside")
        s.loc[fill, "signal"] = interp_sig[fill]
        s.loc[fill, "total_visits"] = interp_tot[fill].round()
        s.loc[fill, "flu_like_visits"] = (s.loc[fill, "signal"] * s.loc[fill, "total_visits"] / 100).round()
        report.warn("filled_gaps", f"{int(fill.sum())} missing week(s) in short gaps (2 weeks or less) were "
                    "estimated from the weeks around them and are marked as estimated.",
                    s.loc[fill, "ws"].dt.date)
    if long_gap.any():
        starts = s.loc[long_gap & ~long_gap.shift(fill_value=False), "ws"].dt.date
        report.warn("long_gap", f"{int(long_gap.sum())} week(s) are missing in gaps longer than 2 weeks "
                    f"(starting {_short(starts)}). They were not filled; forecasts need the most recent "
                    "weeks to be complete.", s.loc[long_gap, "ws"].dt.date)
    s["imputed"] = fill

    yw = [epiweek(d) for d in s["ws"]]
    s["year"], s["week"] = [y for y, _ in yw], [w for _, w in yw]
    s["yw"] = s["year"] * 100 + s["week"]
    s["season"] = [season_of(y, w, profile) for y, w in yw]
    s["week_of_season"] = [week_of_season(y, w, profile) for y, w in yw]
    s["week_start_date"] = s["ws"].dt.date.astype(str)

    # consecutive recent weeks (after filling short gaps)
    have = s["signal"].notna().to_numpy()
    recent = 0
    for v in have[::-1]:
        if not v:
            break
        recent += 1
    if recent < MIN_RECENT_WEEKS:
        report.block("too_few_recent_weeks", f"Only {recent} consecutive recent week(s) of data; at least "
                     f"{MIN_RECENT_WEEKS} are needed to make a forecast.")

    _warn_spikes(s, report)
    _warn_incomplete(s, report)
    if latest_national_yw is not None:
        last = s["ws"].iloc[-1].date()
        nat_last = week_start(latest_national_yw // 100, latest_national_yw % 100)
        lag = (nat_last - last).days // 7
        if lag > 2:
            report.warn("stale_data", f"Your latest week ({last}) is {lag} weeks older than the latest "
                        "country-level data. Add your recent weeks for an up-to-date forecast.")
    cols = ["week_start_date", "year", "week", "yw", "season", "week_of_season", "flu_like_visits",
            "total_visits", "signal", "imputed", "observed"]
    return s[cols]


def _warn_spikes(s, report):
    """A ONE-WEEK spike or drop: the week differs from BOTH neighbours by more than 3x the typical weekly change
    (in the same direction), i.e. it jumps and comes straight back. The latest week can only be compared with
    the week before, so it is flagged as 'possible' when its jump alone is that large."""
    x = s["signal"]
    d = x.diff().abs()
    typical = d.median()
    if not typical or np.isnan(typical):
        return
    up_prev, up_next = x - x.shift(1), x - x.shift(-1)
    big = 3 * typical
    blip = ((up_prev > big) & (up_next > big)) | ((up_prev < -big) & (up_next < -big))
    if blip.any():
        report.warn("spike", "A one-week spike or drop in the flu-like share (more than 3x the usual weekly change, "
                    "then straight back). Check these weeks for data-entry errors.", s.loc[blip, "ws"].dt.date)
    if len(x) >= 2 and abs(up_prev.iloc[-1]) > big:
        report.warn("latest_jump", "The latest week's flu-like share changed by more than 3x the usual weekly "
                    "change. If it is not a data-entry error, flu activity may be changing quickly.",
                    [s["ws"].iloc[-1].date()])


def _warn_incomplete(s, report):
    """Possible incomplete reporting: total visits below 50% of the median of the previous 8 weeks."""
    trailing = s["total_visits"].shift(1).rolling(8, min_periods=4).median()
    low = s["observed"] & (s["total_visits"] < 0.5 * trailing)
    if low.any():
        report.warn("incomplete_week", "Total visits in these weeks are less than half the usual number; "
                    "reporting may be incomplete.", s.loc[low, "ws"].dt.date)


def check_upload(source, filename=None, existing=None, latest_national_yw=None, today=None):
    """Read + check one upload, merge with the existing observed weeks, then check the whole series.
    Returns (observed_rows or None, series or None, report)."""
    report = DataCheckReport()
    try:
        raw = read_table(source, filename)
    except Exception as e:
        report.block("unreadable_file", f"The file could not be read as CSV or Excel ({type(e).__name__}).")
        return None, None, report
    new = check_file(raw, report, today)
    if new is None:
        return None, None, report
    obs = merge_weeks(existing, new, report)
    if callable(latest_national_yw):                             # look it up now that the dates are known
        last = obs.iloc[-1]
        latest_national_yw = latest_national_yw(int(last["year"]) * 100 + int(last["week"]))
    series = complete_series(obs, report, latest_national_yw)
    return obs, series, report
