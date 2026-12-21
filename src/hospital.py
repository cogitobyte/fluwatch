"""The hospital engine: workspace -> data checks -> own lines -> 1-2 week forecast -> backtest.

A hospital is just a weekly series of flu-like visits and total visits. No region is ever needed:
  - lines come from the hospital's OWN history (compute_lines; provisional lines if history is short),
  - the model is the Phase 1 location-free model (models/flu/), which judges a location against its own lines,
  - the only outside input is the country-level flu signal (src/national.py).

Bands are shown as Normal / Elevated / High (internally Low / Medium / High).

Confidence ladder:  High (own lines)  ->  Reduced (provisional lines)  ->  Low (stale country-level data on top)
                    ->  no forecast: "Not enough history yet" (no lines) / "Not enough data" (blocked, < 5 weeks).
"""
import io
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import config as C
from . import national as N
from . import storage as S
from .epiweek import week_start
from .features_relative import allowed_features, build_relative_features
from .hospital_checks import DataCheckReport, check_upload
from .labels import band, compute_lines, provisional_lines
from .profiles import FLU

P = FLU
FEATS = allowed_features(P)
DISPLAY = P.display_names                                   # Low/Medium/High -> Normal/Elevated/High
ORDER = {"Low": 0, "Medium": 1, "High": 2}
LADDER = ["High", "Reduced", "Low"]
NOT_ENOUGH_HISTORY = "Not enough history yet"
NOT_ENOUGH_DATA = "Not enough data"


# ---------------------------------------------------------------- workspace

def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "hospital"


class Workspace:
    """One hospital: profile.json, weekly.csv (cleaned series), uploads/, checks.json, settings.json.

    Kept in a store (src/storage.py): a folder under data/hospitals/ locally, or the visitor's own memory
    on Streamlit Community Cloud. Every read and write goes through read_bytes / write_bytes below.
    Workspace(path) still opens a folder on disk (command line and older tests)."""

    def __init__(self, path=None, store=None, slug=None):
        if store is None:                                       # Workspace(Path("data/hospitals/x"))
            path = Path(path)
            store, slug = S.DiskStore(path.parent), path.name
        self.store, self.slug = store, slug
        self.path = store.path(slug)                            # a real folder only for a DiskStore
        self.profile = json.loads(self.read_text("profile.json"))

    # -- file access (through the store)
    def exists(self, name):
        return self.store.exists(self.slug, name)

    def read_bytes(self, name):
        return self.store.read_bytes(self.slug, name)

    def read_text(self, name):
        return self.read_bytes(name).decode("utf-8")

    def write_bytes(self, name, data):
        self.store.write_bytes(self.slug, name, data)

    def write_text(self, name, text):
        self.write_bytes(name, text.encode("utf-8"))

    # -- create / open
    @classmethod
    def create(cls, name, root=None, store=None, **extra):
        store = store or S.DiskStore(root or C.HOSPITALS_DIR)
        slug = slugify(name)
        if not store.exists(slug, "profile.json"):
            prof = {"name": name, "created": date.today().isoformat(), **extra}
            store.write_bytes(slug, "profile.json", json.dumps(prof, indent=2).encode("utf-8"))
        return cls(store=store, slug=slug)

    @classmethod
    def open(cls, slug, root=None, store=None):
        return cls(store=store or S.DiskStore(root or C.HOSPITALS_DIR), slug=slug)

    @property
    def name(self):
        return self.profile["name"]

    @property
    def is_demo(self):
        return bool(self.profile.get("demo"))

    # -- stored data
    def series(self):
        return pd.read_csv(io.BytesIO(self.read_bytes("weekly.csv"))) if self.exists("weekly.csv") else None

    def checks(self):
        return DataCheckReport.from_dict(json.loads(self.read_text("checks.json"))) if self.exists("checks.json") else None

    def national(self, upto_yw=None, allow_fetch=True):
        """Demo hospitals are pinned to the country-level snapshot they were built with; real uploads use live data."""
        snap = self.profile.get("national_snapshot")
        if snap:
            return N.get_national(snapshot=C.ROOT / snap)
        return N.get_national(upto_yw=upto_yw, allow_fetch=allow_fetch)

    # -- adding data
    def upload(self, source, filename, today=None, allow_fetch=True):
        """Check an uploaded file (CSV/XLSX), merge it with the stored weeks, save. Returns the check report."""
        filename = Path(filename).name
        data = source if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.write_bytes(f"uploads/{stamp}_{filename}", data)
        return self._apply(data, filename, today, allow_fetch)

    def add_week(self, week_start_date, flu_like_visits, total_visits, today=None, allow_fetch=True):
        """Append (or correct) a single week. It is re-validated with the whole series."""
        row = pd.DataFrame([{"week_start": str(week_start_date), "flu_like_visits": flu_like_visits,
                             "total_visits": total_visits}]).to_csv(index=False).encode()
        return self._apply(row, "one_week.csv", today, allow_fetch)

    def _apply(self, data, filename, today, allow_fetch):
        existing = self.series()
        latest = (lambda yw: self.national(yw, allow_fetch).latest_yw)
        obs, series, report = check_upload(data, filename, existing=existing, latest_national_yw=latest, today=today)
        if series is not None:
            self.write_text("weekly.csv", series.to_csv(index=False))
        self.write_text("checks.json", json.dumps(report.to_dict(), indent=2))
        return report


# ---------------------------------------------------------------- lines

@dataclass
class Lines:
    kind: str | None                 # "own", "provisional" or None
    epi: float = np.nan
    high: float = np.nan
    confidence: str = NOT_ENOUGH_HISTORY
    reason: str = ""


def lines_for_season(series, s):
    """The hospital's lines for season s, from its OWN earlier seasons only (never state data)."""
    own = compute_lines(series, series["nonflu"], P, seasons=[s]).iloc[0]
    if pd.notna(own["epi_thr"]) and pd.notna(own["high_thr"]):
        return Lines("own", own["epi_thr"], own["high_thr"], "High",
                     "Your own epidemic and High lines, from your past seasons.")
    epi, high, why, nq = provisional_lines(series, series["nonflu"], s, P)
    past = series[(series["season"] < s) & series["signal"].notna()]["season"].nunique()
    if pd.notna(epi):
        return Lines("provisional", epi, high, "Reduced",
                     f"You have {past} season{'s' if past != 1 else ''} of data, so these lines are estimated. "
                     f"They'll firm up after {P.epi_seasons} seasons.")
    return Lines(None, reason=f"Not enough past data to set your lines yet ({why}).")


def weeks_until_next_season(yw):
    y, w = yw // 100, yw % 100
    start_year = y if w < P.season_start_week else y + 1
    return (week_start(start_year, P.season_start_week) - week_start(y, w)).days // 7


# ---------------------------------------------------------------- features

def prepare(series, nat):
    """Series + country-level data -> one row per week with lines (per season), band and location-free features."""
    s = series.copy()
    s = s.drop(columns=[c for c in ["nonflu"] + N.CONTEXT if c in s.columns])
    s = s.merge(N.align(nat, s["yw"]), on="yw", how="left")
    lines = {season: lines_for_season(s, season) for season in sorted(s["season"].unique())}
    s["epi_thr"] = s["season"].map(lambda x: lines[x].epi)
    s["high_thr"] = s["season"].map(lambda x: lines[x].high)
    s["lines_kind"] = s["season"].map(lambda x: lines[x].kind)
    s["label"] = band(s["signal"], s["epi_thr"], s["high_thr"])
    s["hospital"] = "this"
    feat = build_relative_features(s, s[["yw"] + N.CONTEXT].drop_duplicates("yw"), group="hospital", profile=P)
    return feat, lines


def load_models(kind="deployed"):
    prefix = "model" if kind == "deployed" else "backtest_demo"
    return {h: joblib.load(C.MODEL_DIR / P.name / f"{prefix}_h{h}.joblib") for h in P.horizons}


# ---------------------------------------------------------------- forecast

@dataclass
class HorizonForecast:
    h: int
    week_start: str
    probabilities: dict              # {"Normal": p, "Elevated": p, "High": p}
    band: str                        # most likely band (display name)
    chance: float                    # its probability
    visits_low: int                  # expected flu-like visits range for that band
    visits_high: int
    visits_mid: int                  # probability-weighted midpoint


@dataclass
class HospitalForecast:
    name: str
    status: str                      # "forecast", "not_enough_history", "not_enough_data"
    confidence: str                  # High / Reduced / Low / Not enough history yet / Not enough data
    confidence_reason: str
    latest_week: str = ""
    latest_signal: float = np.nan
    band_now: str = ""
    lines_kind: str = ""
    epi: float = np.nan
    high: float = np.nan
    expected_total_visits: int = 0
    horizons: list = field(default_factory=list)
    why: str = ""
    notes: list = field(default_factory=list)
    demo: bool = False

    def text_fields(self):
        """Every user-facing string (used by the no-place-names test)."""
        out = [self.name, self.confidence, self.confidence_reason, self.band_now, self.why, *self.notes]
        for hz in self.horizons:
            out += [hz.band, *hz.probabilities.keys()]
        return out

    def to_dict(self):
        return asdict(self)


def _why(row, prev_rows):
    """A short, plain-words reason from the features."""
    x = prev_rows["signal"].tolist() + [row["signal"]]
    ups = downs = 0
    for a, b in zip(x[-2::-1], x[::-1]):                    # walk back from the latest week
        if b > a and downs == 0:
            ups += 1
        elif b < a and ups == 0:
            downs += 1
        else:
            break
    if ups >= 2:
        trend = f"has risen {ups} weeks in a row"
    elif downs >= 2:
        trend = f"has fallen {downs} weeks in a row"
    elif ups == 1:
        trend = "rose this week"
    elif downs == 1:
        trend = "fell this week"
    else:
        trend = "is unchanged from last week"
    if row["signal"] >= row["high_thr"]:
        where = "is above your High line"
    elif row["signal"] >= row["epi_thr"]:
        where = f"is {100 * row['rel_high']:.0f}% of the way to your High line"
    else:
        where = f"is below your epidemic line ({100 * row['rel']:.0f}% of it)"
    nat = "rising" if row["nat_ili_diff1"] > 0 else "falling" if row["nat_ili_diff1"] < 0 else "steady"
    return f"Flu-like share {trend} and {where}; the country-level flu signal is {nat}."


def _band_interval(b, epi, high, peak):
    if b == "Low":
        return 0.0, epi
    if b == "Medium":
        return epi, high
    return high, (peak if pd.notna(peak) and peak > high else 1.5 * high)


def forecast_from_series(name, series, nat, models, demo=False, report=None):
    """The forecast for the LATEST week of `series` (a pure function: the workspace is only storage)."""
    if series is None or (report is not None and not report.ok):
        reason = "; ".join(i.message for i in report.blocking) if report else "No data uploaded yet."
        return HospitalForecast(name, "not_enough_data", NOT_ENOUGH_DATA, reason, demo=demo)
    feat, lines = prepare(series, nat)
    last = feat.iloc[-1]
    L = lines[last["season"]]
    base = dict(name=name, demo=demo, latest_week=last["week_start_date"], latest_signal=float(last["signal"]),
                lines_kind=L.kind or "", epi=float(L.epi), high=float(L.high))
    if L.kind is None:
        n = weeks_until_next_season(int(last["yw"]))
        reason = (f"{L.reason} Estimated lines become possible once you have a full earlier season: from the start "
                  f"of the next flu season, in about {n} weeks, if you keep adding your weekly data.")
        return HospitalForecast(status="not_enough_history", confidence=NOT_ENOUGH_HISTORY,
                                confidence_reason=reason, **base)
    if last[FEATS].isna().any():
        return HospitalForecast(status="not_enough_data", confidence=NOT_ENOUGH_DATA,
                                confidence_reason="The most recent 5 weeks must be complete to make a forecast.", **base)

    confidence, reason, notes = L.confidence, L.reason, []
    behind = N.weeks_behind(int(last["yw"]), nat)
    if behind >= 2:                                          # 1 week behind = CDC's normal publication delay
        confidence = LADDER[min(LADDER.index(confidence) + 1, len(LADDER) - 1)]
        notes.append(N.stale_message(nat))
        reason += f" Lowered one step: the country-level data is {behind} weeks behind your latest week."
    if L.kind == "provisional":
        notes.append(L.reason)

    X = feat.iloc[[-1]][FEATS]
    T = int(round(series["total_visits"].dropna().tail(4).median()))
    peak = series.loc[series.index[:-1], "signal"].max()
    horizons = []
    for h in P.horizons:
        m = models[h]
        proba = dict(zip(m.classes_, m.predict_proba(X)[0]))
        best = max(proba, key=proba.get)
        lo, hi = _band_interval(best, L.epi, L.high, peak)
        mid = sum(p * np.mean(_band_interval(b, L.epi, L.high, peak)) for b, p in proba.items())
        y, w = int(last["year"]), int(last["week"])
        horizons.append(HorizonForecast(
            h=h, week_start=(week_start(y, w) + pd.Timedelta(weeks=h)).isoformat(),
            probabilities={DISPLAY[b]: round(float(proba[b]), 3) for b in P.band_names},
            band=DISPLAY[best], chance=round(float(proba[best]), 3),
            visits_low=int(round(lo * T / 100)), visits_high=int(round(hi * T / 100)),
            visits_mid=int(round(mid * T / 100))))
    return HospitalForecast(status="forecast", confidence=confidence, confidence_reason=reason,
                            band_now=DISPLAY[last["label"]], expected_total_visits=T, horizons=horizons,
                            why=_why(last, feat.iloc[-5:-1]), notes=notes, **base)


def forecast_hospital(workspace, allow_fetch=True):
    series = workspace.series()
    nat = workspace.national(int(series["yw"].iloc[-1]) if series is not None else None, allow_fetch)
    return forecast_from_series(workspace.name, series, nat, load_models(), workspace.is_demo, workspace.checks())


# ---------------------------------------------------------------- backtest

@dataclass
class Backtest:
    weeks_right: dict                # {h: (right, total)}
    rises_caught: dict               # {h: (caught, total)}
    false_alarms: dict               # {h: n}
    timeline: pd.DataFrame           # per week: what happened vs what was forecast 1 week before
    headline: str
    model_note: str


def backtest_from_series(series, nat, models, demo=False):
    """For every past week with lines, forecast 1 and 2 weeks ahead with ONLY data up to that week
    (features are causal; lines come from earlier seasons) and compare with what actually happened.
      - a RISE is a week whose band goes up into Elevated or High;
        it is caught h weeks early if the forecast made h weeks before said that band or higher;
      - a FALSE ALARM is a forecast that warned of a rise (band above the current one) that didn't happen.
    Weeks that were estimated (filled gaps) are never used as the forecast week or as the outcome."""
    feat, _ = prepare(series, nat)
    feat = feat.reset_index(drop=True)
    usable = feat["label"].notna() & feat[FEATS].notna().all(axis=1) & ~feat["imputed"].astype(bool)
    rows = []
    for h in P.horizons:
        t_idx = feat.index[usable & (feat.index + h < len(feat))]
        target = feat.loc[t_idx + h].reset_index(drop=True)
        ok = (target["label"].notna() & target["observed"].astype(bool)).to_numpy()
        t_idx = t_idx[ok]
        if not len(t_idx):
            continue
        pred = models[h].predict(feat.loc[t_idx, FEATS])
        rows.append(pd.DataFrame({"h": h, "t": t_idx, "target": t_idx + h, "pred": pred,
                                  "band_t": feat.loc[t_idx, "label"].to_numpy(),
                                  "actual": feat.loc[t_idx + h, "label"].to_numpy()}))
    bt = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["h", "t", "target", "pred", "band_t", "actual"])
    o = lambda s: s.map(ORDER)                                                     # noqa: E731

    weeks_right, rises, false_alarms = {}, {}, {}
    for h in P.horizons:
        b = bt[bt["h"] == h]
        weeks_right[h] = (int((b["pred"] == b["actual"]).sum()), int(len(b)))
        lab = feat["label"]
        rise_weeks = [r for r in b["target"]
                      if r >= 1 and pd.notna(lab[r - 1]) and ORDER[lab[r]] > ORDER[lab[r - 1]] and lab[r] != "Low"]
        caught = b[b["target"].isin(rise_weeks) & (o(b["pred"]) >= o(b["actual"]))]
        rises[h] = (int(len(caught)), int(len(rise_weeks)))
        false_alarms[h] = int(((o(b["pred"]) > o(b["band_t"])) & (o(b["actual"]) <= o(b["band_t"]))).sum())

    b1 = bt[bt["h"] == 1].set_index("target")
    tl = feat.loc[b1.index, ["week_start_date", "signal", "label"]].copy()
    tl["forecast_1wk_before"] = b1["pred"]
    tl["right"] = tl["label"] == tl["forecast_1wk_before"]
    tl["band"] = tl["label"].map(DISPLAY)
    tl["forecast_1wk_before"] = tl["forecast_1wk_before"].map(DISPLAY)
    tl = tl.drop(columns="label").reset_index(drop=True)

    r, n = weeks_right[1]
    c, R = rises[1]
    if n:
        headline = (f"Over {n} past weeks, EpiTrend's next-week forecast was right {r} times ({100 * r / n:.0f}%). "
                    f"It warned 1 week early on {c} of {R} rises into Elevated or High, with {false_alarms[1]} "
                    "false alarms.")
        if n < 26:
            headline += (f" That is fewer than half a season of past weeks, so it says little yet; it becomes "
                         "meaningful as your history grows.")
    else:
        headline = "Not enough past weeks with lines yet to show how EpiTrend would have done."
    note = ("Backtest uses a model that never saw this hospital's source data." if demo else
            "Backtest uses the deployed model. It never saw your hospital, but it was trained on other locations "
            "during the same seasons, so these results may be slightly optimistic.")
    return Backtest(weeks_right, rises, false_alarms, tl, headline, note)


def backtest_hospital(workspace, allow_fetch=True):
    series = workspace.series()
    if series is None or not workspace.checks().ok:
        return None
    nat = workspace.national(int(series["yw"].iloc[-1]), allow_fetch)
    models = load_models("backtest_demo" if workspace.is_demo else "deployed")
    return backtest_from_series(series, nat, models, workspace.is_demo)


# ---------------------------------------------------------------- command line

def cli(argv):
    """python run.py hospital --file <csv|xlsx> [--name "..."]      check, forecast and backtest an upload
       python run.py hospital --demo general|urgent                  the same for a demo hospital"""
    def arg(flag):
        return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else None

    if arg("--demo"):
        from .demo import DEMO_UI_NOTE, load_demo
        ws = load_demo(arg("--demo"))
        print(DEMO_UI_NOTE)
    elif arg("--file"):
        path = Path(arg("--file"))
        ws = Workspace.create(arg("--name") or path.stem.replace("_", " ").title())
        ws.upload(path, path.name)
    else:
        print(cli.__doc__)
        return
    print(f"\n=== {ws.name} === (workspace: {ws.path.relative_to(C.ROOT)})")
    print("\nData check:")
    print("\n".join("  " + line for line in ws.checks().lines()))
    f = forecast_hospital(ws)
    print(f"\nConfidence: {f.confidence}. {f.confidence_reason}")
    if f.status == "forecast":
        print(f"Latest week {f.latest_week}: flu-like share {f.latest_signal:.2f}%, now {f.band_now} "
              f"(lines: {f.lines_kind}; epidemic {f.epi:.2f}%, High {f.high:.2f}%)")
        for hz in f.horizons:
            when = "Next week" if hz.h == 1 else "In 2 weeks"
            probs = ", ".join(f"{k} {100 * v:.0f}%" for k, v in hz.probabilities.items())
            print(f"  {when} ({hz.week_start}): {hz.band} ({100 * hz.chance:.0f}%). Expected flu-like visits "
                  f"{hz.visits_low}-{hz.visits_high}, probability-weighted about {hz.visits_mid}.  [{probs}]")
        print(f"Why: {f.why}")
        for n in f.notes:
            print(f"Note: {n}")
        bt = backtest_hospital(ws)
        if bt is not None:
            print(f"\nBacktest: {bt.headline}\n  ({bt.model_note})")
