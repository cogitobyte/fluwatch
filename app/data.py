"""Data loading and small formatting helpers, shared by every page.

The app only READS files the pipeline already produced. No model is trained or loaded here:
  data/processed/predictions_latest.csv  latest outlook per state
  data/processed/labelled.csv            weekly %ILI history, the two lines and the band
  data/processed/final_test_results.csv  headline metrics on the locked test seasons
  data/processed/test_predictions.csv    locked-test forecasts (season replay)
  models/model_card.json                 model description (About page)
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
MODEL_CARD = ROOT / "models" / "model_card.json"

BANDS = ["Low", "Medium", "High"]
DEFAULT_STATE = "West Virginia"

# State name -> 2-letter code for the plotly US map. NYC, Puerto Rico and the Virgin Islands
# have no code on that map, so the Map page lists them in "Not shown on map".
STATE_CODES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}
CODE_TO_STATE = {v: k for k, v in STATE_CODES.items()}


# ---------------------------------------------------------------------------
# Loading (cached: each file is read from disk only once)
# ---------------------------------------------------------------------------
@st.cache_data
def load_csv(name, usecols=None):
    """Read one processed CSV. Returns None (instead of crashing) if the file is missing."""
    path = DATA / name
    if not path.exists():
        return None
    df = pd.read_csv(path, usecols=usecols)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
    if "stale" in df.columns:  # make sure stale is a real True/False, even if saved as text
        df["stale"] = df["stale"].astype(str).str.strip().str.lower().eq("true")
    return df


def load_predictions():
    return load_csv("predictions_latest.csv")


def load_history():
    # "patients" is only used to flag weeks with incomplete reporting on the trend chart
    return load_csv("labelled.csv",
                    usecols=["state", "season", "date", "ili", "patients", "epi_thr", "high_thr", "label"])


def load_results():
    return load_csv("final_test_results.csv")


def load_test():
    return load_csv("test_predictions.csv")


@st.cache_data
def load_model_card():
    if not MODEL_CARD.exists():
        return {}
    try:
        return json.loads(MODEL_CARD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------
# Formatting helpers (missing values always become "n/a", never a crash)
# ---------------------------------------------------------------------------
def is_missing(x):
    return x is None or x is pd.NaT or (isinstance(x, float) and pd.isna(x))


def pct(p):
    """0.826 -> '83%'; missing -> 'n/a'."""
    return "n/a" if is_missing(p) else f"{100 * float(p):.0f}%"


def num(x, unit=""):
    """2.9553 -> '2.96'; missing -> 'n/a'."""
    return "n/a" if is_missing(x) else f"{float(x):.2f}{unit}"


def fdate(d):
    """Timestamp -> '22 Oct 2026'; missing -> 'unknown date'."""
    if is_missing(d) or pd.isna(d):
        return "unknown date"
    return f"{d.day} {d:%b %Y}"


def band_or_none(b):
    """The band if it is one of Low/Medium/High, otherwise None (missing or unexpected)."""
    return b if b in BANDS else None


def band_prob_h1(row, band):
    """Chance (0-1) the model gives to `band` next week, or None."""
    if band is None:
        return None
    p = row.get(f"p_{band.lower()}_h1")
    return None if is_missing(p) else float(p)


def data_date(pred):
    """Newest data date across non-stale states (what the header calls 'Data updated')."""
    fresh = pred.loc[~pred["stale"], "date"] if "stale" in pred else pred["date"]
    d = fresh.max() if fresh.notna().any() else pred["date"].max()
    return d


def trend_word(row, hist=None):
    """'rising' / 'falling' / 'steady' from the model's why-text, falling back to the last weekly change."""
    why = row.get("why") if isinstance(row.get("why"), str) else ""
    if "risen" in why:
        return "rising"
    if "fallen" in why:
        return "falling"
    if "flat" in why:
        return "steady"
    if hist is not None and hist["ili"].notna().sum() >= 2:
        last2 = hist.dropna(subset=["ili"]).sort_values("date")["ili"].tail(2).tolist()
        if last2[1] > last2[0]:
            return "rising"
        if last2[1] < last2[0]:
            return "falling"
        return "steady"
    return "trend unknown"


def position_words(band):
    return {"Low": "below the epidemic line", "Medium": "between the lines",
            "High": "above the High line"}.get(band, "at an unknown level")
