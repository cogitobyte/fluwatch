"""Country-level flu signal for hospitals (the model's national context + quiet-week flags).

The location-free model needs, for every hospital week:
    nat_ili, nat_ili_diff1, nat_pct_pos, nat_pct_pos_diff1     (the "country-level flu signal")
and the quiet-week flags used to build a hospital's lines.

Where the numbers come from, in order:
  1. the BUNDLED table data/processed/national.csv (built from the CDC files in data/raw/)
  2. a local CACHE of weeks fetched earlier (data/raw/national_cache*.csv)
  3. a FETCH from CMU Delphi Epidata, only for weeks we don't have yet
If the fetch fails, the last available week is carried forward and the caller is told how stale it is.

Definitions are kept IDENTICAL to the training data:
  - nat_ili     = the AVERAGE of the reporting locations' unweighted %ILI (not Delphi's pooled national
                  %ILI, which divides all visits by all patients and comes out higher). So we fetch each
                  location's ILINet row and average them, as load_all() + national_context() do.
  - nat_pct_pos = flu-positive tests / tests, summed over the LOCATIONS' clinical-lab rows (as
                  load_national_lab does). Delphi's own national row also counts specimens not assigned to
                  any location and comes out slightly lower, so we fetch the location rows and sum them.
  - quiet weeks = load.flag_quiet_weeks (same rule as the state pipeline).
All fetching lives in this module; the base URL and endpoint names are in config.py.
"""
import json
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config as C
from .epiweek import season_of
from .load import flag_quiet_weeks, load_ili, load_national_lab

# ILINet location names (as in data/raw/ILINet.csv) -> Delphi region codes. Internal only.
LOCATION_CODES = {
    "Alabama": "al", "Alaska": "ak", "Arizona": "az", "Arkansas": "ar", "California": "ca", "Colorado": "co",
    "Connecticut": "ct", "Delaware": "de", "District of Columbia": "dc", "Florida": "fl", "Georgia": "ga",
    "Hawaii": "hi", "Idaho": "id", "Illinois": "il", "Indiana": "in", "Iowa": "ia", "Kansas": "ks",
    "Kentucky": "ky", "Louisiana": "la", "Maine": "me", "Maryland": "md", "Massachusetts": "ma",
    "Michigan": "mi", "Minnesota": "mn", "Mississippi": "ms", "Missouri": "mo", "Montana": "mt",
    "Nebraska": "ne", "Nevada": "nv", "New Hampshire": "nh", "New Jersey": "nj", "New Mexico": "nm",
    "New York": "ny_minus_jfk",            # ILINet's "New York" excludes New York City
    "New York City": "jfk", "North Carolina": "nc", "North Dakota": "nd", "Ohio": "oh", "Oklahoma": "ok",
    "Oregon": "or", "Pennsylvania": "pa", "Puerto Rico": "pr", "Rhode Island": "ri", "South Carolina": "sc",
    "South Dakota": "sd", "Tennessee": "tn", "Texas": "tx", "Utah": "ut", "Vermont": "vt",
    "Virgin Islands": "vi", "Virginia": "va", "Washington": "wa", "West Virginia": "wv", "Wisconsin": "wi",
    "Wyoming": "wy",
}
CONTEXT = ["nat_ili", "nat_ili_diff1", "nat_pct_pos", "nat_pct_pos_diff1"]
TABLE_COLS = ["year", "week", "nat_ili", "n_locations", "positives", "tests", "nat_pct_pos"]


@dataclass
class NationalData:
    table: pd.DataFrame                      # one row per week: yw, season, the 4 context columns, nonflu
    latest_yw: int                           # newest week we have country-level data for
    source: str                              # "bundled", "bundled+cache", "snapshot"
    notes: list = field(default_factory=list)


# ---------------------------------------------------------------- bundled table

def build_bundled(path=C.NATIONAL_FILE):
    """Country-level weekly table from the CDC files in data/raw/ (same numbers the model was trained on)."""
    ili = load_ili()
    nat = (ili.groupby(["year", "week"]).agg(nat_ili=("ili", "mean"), n_locations=("ili", "count"))
              .reset_index())
    old = pd.read_csv(C.LAB_OLD_FILE, skiprows=1, na_values="X")
    new = pd.read_csv(C.LAB_NEW_FILE, skiprows=1, na_values="X")
    lab = pd.concat([d.rename(columns={"YEAR": "year", "WEEK": "week", "TOTAL SPECIMENS": "tests",
                                       "PERCENT POSITIVE": "pct"})[["year", "week", "tests", "pct"]]
                     for d in (old, new)], ignore_index=True)
    lab["positives"] = lab["tests"] * lab["pct"] / 100
    lab = lab.groupby(["year", "week"])[["positives", "tests"]].sum().reset_index()
    lab["nat_pct_pos"] = 100 * lab["positives"] / lab["tests"]
    table = nat.merge(lab, on=["year", "week"], how="outer").sort_values(["year", "week"])
    table = table[table["nat_ili"].notna() | table["tests"].gt(0)][TABLE_COLS]
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False)
    return table


def _bundled():
    """The bundled table, rebuilt automatically when newer CDC files have been put in data/raw/."""
    raw_files = [C.ILI_FILE, C.LAB_OLD_FILE, C.LAB_NEW_FILE]
    if not C.NATIONAL_FILE.exists() or \
            C.NATIONAL_FILE.stat().st_mtime < max(f.stat().st_mtime for f in raw_files):
        build_bundled()
    return pd.read_csv(C.NATIONAL_FILE)


def _concat(frames):
    return pd.concat([f for f in frames if len(f)], ignore_index=True)


# ---------------------------------------------------------------- fetching (Delphi)

def _get(endpoint, params):
    """One Delphi request. Returns the list of rows ([] if Delphi has no rows for those weeks)."""
    import requests
    r = requests.get(C.DELPHI_BASE_URL + endpoint + "/", params=params, timeout=30)
    r.raise_for_status()
    js = r.json()
    if js.get("result") == 1:
        return js["epidata"]
    if js.get("result") == -2:                                   # "no results": not published yet
        return []
    if js.get("result") == -3:                                   # legacy endpoint retired for these weeks
        raise RetiredEndpoint(js.get("message", ""))
    raise RuntimeError(f"Delphi {endpoint}: {js.get('message')}")


class RetiredEndpoint(RuntimeError):
    """Delphi's legacy fluview endpoints stopped serving data after 2026-09-22 (found 2026-12-20).
    The V5 replacement (fluview_ilinet / fluview_resp_lab_clinical) needs a new client here."""


def fetch_weeks(first_yw, last_yw):
    """Fetch per-location ILINet rows and per-location clinical-lab rows for an epiweek range from Delphi.
    Returns (locations DataFrame, lab DataFrame). Raises on network / API errors."""
    weeks = f"{first_yw}-{last_yw}"
    regions = ",".join(LOCATION_CODES.values())
    loc = pd.DataFrame(_get(C.DELPHI_ILINET, {"regions": regions, "epiweeks": weeks}))
    lab = pd.DataFrame(_get(C.DELPHI_CLINICAL_LAB, {"regions": regions, "epiweeks": weeks}))
    if len(loc):
        loc = loc[["region", "epiweek", "issue", "num_ili", "num_patients", "ili"]]
    if len(lab):
        lab = lab[["region", "epiweek", "issue", "total_specimens", "percent_positive"]]
    return loc, lab


def derive_national(loc, lab):
    """Delphi rows -> country-level rows with OUR definitions (average of locations' %ILI; pooled positivity)."""
    rows = pd.DataFrame(columns=TABLE_COLS)
    if len(loc):
        nat = loc.groupby("epiweek").agg(nat_ili=("ili", "mean"), n_locations=("ili", "count")).reset_index()
        rows = nat
    if len(lab):
        lab = lab.assign(positives=lab["total_specimens"] * lab["percent_positive"] / 100)   # as load_national_lab
        lb = lab.groupby("epiweek").agg(positives=("positives", "sum"), tests=("total_specimens", "sum")).reset_index()
        lb["nat_pct_pos"] = 100 * lb["positives"] / lb["tests"]
        rows = rows.merge(lb, on="epiweek", how="outer") if len(rows) else lb
    if not len(rows):
        return pd.DataFrame(columns=TABLE_COLS)
    rows["year"], rows["week"] = rows["epiweek"] // 100, rows["epiweek"] % 100
    return rows.reindex(columns=TABLE_COLS)


def _append_cache(path, new, keys):
    if not len(new):
        return
    old = pd.read_csv(path) if path.exists() else pd.DataFrame()
    both = pd.concat([old, new], ignore_index=True).drop_duplicates(keys, keep="last")
    path.parent.mkdir(parents=True, exist_ok=True)
    both.to_csv(path, index=False)


def _cache_table():
    return pd.read_csv(C.NATIONAL_CACHE) if C.NATIONAL_CACHE.exists() else pd.DataFrame(columns=TABLE_COLS)


def update_cache(upto_yw, force=False):
    """Fetch every week after our newest one, up to `upto_yw`, and add it to the cache.
    Returns a note for the user, or None if nothing needed fetching. Never raises."""
    have = _concat([_bundled(), _cache_table()])
    have = have[have["nat_ili"].notna()]
    newest = int((have["year"] * 100 + have["week"]).max())
    if upto_yw <= newest:
        return None
    meta = json.loads(C.NATIONAL_CACHE_META.read_text()) if C.NATIONAL_CACHE_META.exists() else {}
    if not force and meta.get("last_try_upto", 0) >= upto_yw and \
            time.time() - meta.get("last_try_time", 0) < C.DELPHI_RETRY_HOURS * 3600:
        return None                                              # asked recently; CDC publishes weekly
    first = newest + 1 if newest % 100 < 52 else (newest // 100 + 1) * 100 + 1
    try:
        loc, lab = fetch_weeks(first, upto_yw)
    except RetiredEndpoint:
        return stale_message(None)
    except Exception as e:                                       # offline, rate-limited, API change...
        return f"Could not fetch newer country-level data ({type(e).__name__}); working offline."
    finally:
        C.NATIONAL_CACHE_META.parent.mkdir(parents=True, exist_ok=True)
        C.NATIONAL_CACHE_META.write_text(json.dumps({"last_try_upto": upto_yw, "last_try_time": time.time()}))
    _append_cache(C.NATIONAL_CACHE_LOCATIONS, loc, ["region", "epiweek"])
    _append_cache(C.NATIONAL_CACHE_LAB, lab, ["region", "epiweek"])
    if C.NATIONAL_CACHE_LOCATIONS.exists():                      # re-derive from ALL cached location rows
        all_loc = pd.read_csv(C.NATIONAL_CACHE_LOCATIONS)
        all_lab = pd.read_csv(C.NATIONAL_CACHE_LAB) if C.NATIONAL_CACHE_LAB.exists() else pd.DataFrame()
        derive_national(all_loc, all_lab).to_csv(C.NATIONAL_CACHE, index=False)
    return None


def cached_location_counts(location):
    """Raw weekly counts for one location from the fetch cache (used to keep the demo data current)."""
    if not C.NATIONAL_CACHE_LOCATIONS.exists():
        return pd.DataFrame(columns=["year", "week", "ili_visits", "patients"])
    loc = pd.read_csv(C.NATIONAL_CACHE_LOCATIONS)
    loc = loc[loc["region"] == LOCATION_CODES[location]]
    return pd.DataFrame({"year": loc["epiweek"] // 100, "week": loc["epiweek"] % 100,
                         "ili_visits": loc["num_ili"], "patients": loc["num_patients"]})


# ---------------------------------------------------------------- the table the model uses

def finish_table(raw):
    """Raw weekly rows -> sorted table with season, yw, weekly changes and quiet-week flags."""
    t = raw.copy()
    t["yw"] = (t["year"] * 100 + t["week"]).astype(int)
    t = t.sort_values("yw").drop_duplicates("yw", keep="last").reset_index(drop=True)
    t["season"] = [season_of(y, w) for y, w in zip(t["year"], t["week"])]
    t["positives"] = t["positives"].fillna(0)
    t["nonflu"] = flag_quiet_weeks(t)                            # same rule as the state pipeline
    t["nat_ili_diff1"] = t["nat_ili"].diff()
    t["nat_pct_pos_diff1"] = t["nat_pct_pos"].diff()
    return t


def get_national(upto_yw=None, snapshot=None, allow_fetch=True):
    """Country-level table covering up to `upto_yw` if possible.

    snapshot    : path to a saved table (demo hospitals are pinned to the snapshot they were built with)
    allow_fetch : False = never touch the internet
    """
    from . import storage                                        # cloud: bundled CDC files only, no fetch,
    if storage.cloud_mode():                                     # so nothing is ever written to data/raw/
        allow_fetch = False
    if snapshot is not None:
        t = finish_table(pd.read_csv(snapshot))
        return NationalData(t, int(t.dropna(subset=["nat_ili"])["yw"].max()), "snapshot")
    notes = []
    if allow_fetch and upto_yw is not None:
        note = update_cache(int(upto_yw))
        if note:
            notes.append(note)
    cache = _cache_table()
    raw = _concat([_bundled(), cache])                          # cache rows (newer) win on overlap
    t = finish_table(raw)
    t = t[t["nat_ili"].notna() & t["nat_pct_pos"].notna()].reset_index(drop=True)
    t["nonflu"] = flag_quiet_weeks(t)
    return NationalData(t, int(t["yw"].max()), "bundled+cache" if len(cache) else "bundled", notes)


def align(nat, yws):
    """Country-level values for each hospital week (list of yw). Weeks after the newest country-level
    week get the LAST available values carried forward (flagged `nat_carried`)."""
    t = nat.table.set_index("yw")
    out = pd.DataFrame({"yw": list(yws)})
    out = out.merge(t[CONTEXT + ["nonflu"]], left_on="yw", right_index=True, how="left")
    out["nat_carried"] = out["yw"] > nat.latest_yw
    last = t.loc[nat.latest_yw]
    for c in CONTEXT:
        out.loc[out["nat_carried"], c] = last[c]
    out["nonflu"] = out["nonflu"].eq(True)                      # weeks without country-level data: not quiet
    return out


def data_end_date(nat):
    """The last day covered by the country-level data: the Saturday ending its newest week."""
    from .epiweek import week_start
    return week_start(nat.latest_yw // 100, nat.latest_yw % 100) + pd.Timedelta(days=6)


def stale_message(nat):
    """The one message users see when the country-level data is behind (app, command line)."""
    if nat is None:
        nat = get_national(allow_fetch=False)
    return f"Country-level data ends {data_end_date(nat).strftime('%d %b %Y').lstrip('0')}. Add newer CDC files to refresh."


def refresh():
    """`python run.py refresh-national`: rebuild the bundled country-level table from the CDC files in data/raw/
    and say how far it now reaches. (It also rebuilds automatically when those files are newer.)"""
    before = pd.read_csv(C.NATIONAL_FILE) if C.NATIONAL_FILE.exists() else None
    table = build_bundled()
    nat = get_national(allow_fetch=False)
    old = "" if before is None else f" (was {int((before['year'] * 100 + before['week']).max())})"
    print(f"Country-level data rebuilt from data/raw/: {len(table)} weeks, newest week {nat.latest_yw}{old}, "
          f"ends {data_end_date(nat).isoformat()}.")
    print("Real hospital forecasts use it from now on. Demo hospitals stay pinned to their snapshots; "
          "run `python run.py demo-data` to rebuild them too.")
    return nat


def weeks_behind(latest_hospital_yw, nat):
    """How many weeks the country-level data lags the hospital's latest week (0 if not behind)."""
    from .epiweek import week_start
    gap = (week_start(latest_hospital_yw // 100, latest_hospital_yw % 100)
           - week_start(nat.latest_yw // 100, nat.latest_yw % 100)).days // 7
    return max(gap, 0)
