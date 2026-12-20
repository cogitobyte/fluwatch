"""The data-in flow (pages/data_in.py): 1 Upload -> 2 Check & learn -> 3 Forecast.

This module holds the parts that don't draw widgets, so tests can check them without a browser:
  - the two sample files (the demo hospitals' committed CSVs) and their chip labels
  - preview(): what a file holds BEFORE anything is saved (weeks, date range, last 5 rows, blocking problems),
    using the engine's own upload check (src/hospital_checks.check_upload, a pure function)
  - reveal_steps(): the five "Check & learn" steps, every number taken from the engine's results
  - the HTML for the preview card, the step pills and the animated reveal (CSS delays; under
    prefers-reduced-motion, or when already played, every step shows ticked at once)
Anything from a user (file name, file cells) goes through html.escape before it is put into HTML.
"""
from dataclasses import dataclass, field
from html import escape as esc

import pandas as pd
import streamlit as st

import components as K
import theme as T
from src import config as C
from src import demo as DM
from src import hospital as H
from src.hospital_checks import DataCheckReport, check_upload, normalise_columns, read_table

PAGE = "pages/data_in.py"
STEP_DELAY = 0.8                     # seconds between revealed steps
SLOW_SECONDS = 3.0                   # engine slower than this -> show every step ticked at once

def _years_label(file):
    """'4 years of data' from the file's own number of weekly rows (213 -> 4, 57 -> 1)."""
    rows = len((C.DEMO_DIR / file).read_text(encoding="utf-8").strip().splitlines()) - 1
    years = max(round(rows / 52), 1)
    return f"{years} year{'s' if years != 1 else ''} of data"


SAMPLES = {key: {"file": DM.DEMOS[key]["file"], "label": _years_label(DM.DEMOS[key]["file"])}
           for key in ("general", "urgent")}


def sample_bytes(key):
    """The committed demo CSV (read only)."""
    return (C.DEMO_DIR / SAMPLES[key]["file"]).read_bytes()


def open_step1(sample=None, tab=None):
    """Go to Step 1, with a sample file pre-selected or none; tab="Add one week" opens that tab."""
    st.session_state["din_step"] = 1
    st.session_state["din_pending"] = {"kind": "sample", "key": sample} if sample else None
    if tab:
        st.session_state["din_tab"] = tab
    st.switch_page(PAGE)


def no_hospital_card(key):
    """Forecast / Prepare opened with no hospital (a link, a bookmark, or a refreshed page on the public
    link, which starts a new session): one line and the way back to Step 1."""
    with st.container(key=f"hero_lilac_{key}"):
        st.html(K.hero_message("No hospital open", "Start at Step 1: upload your weekly totals or try a sample file."))
        if st.button("Go to Step 1 →", type="primary", key=f"{key}_to_step1"):
            open_step1()


# ---------------------------------------------------------------- Step 1: preview

def default_name(ws):
    """The hospital-name box for a dropped file: the open hospital's name, but EMPTY when a demo is open
    (a dropped file never merges into a demo workspace)."""
    return ws.name if ws is not None and not ws.is_demo else ""


@dataclass
class Preview:
    filename: str
    weeks: int = 0
    first: str = ""
    last: str = ""
    rows: pd.DataFrame = field(default_factory=pd.DataFrame)   # last 5 rows: week, flu-like, total
    report: DataCheckReport = field(default_factory=DataCheckReport)
    raw: bool = False              # True: rows as written in a blocked file (unsorted, so no "latest" row)

    @property
    def ok(self):
        return self.report.ok


def preview(data, filename, today=None):
    """What the file holds, checked with the engine's own rules. Nothing is saved."""
    obs, _, report = check_upload(data, filename, existing=None, latest_national_yw=None, today=today)
    p = Preview(filename, report=report)
    if obs is not None and len(obs):
        p.weeks, p.first, p.last = len(obs), obs["week_start_date"].iloc[0], obs["week_start_date"].iloc[-1]
        p.rows = (obs.tail(5)[["week_start_date", "flu_like_visits", "total_visits"]]
                  .rename(columns={"week_start_date": "week"}).reset_index(drop=True))
        return p
    try:                                     # blocked: still show the file's own last rows, as written
        raw = normalise_columns(read_table(data, filename)).dropna(how="all")
        cols = [c for c in ("week_start", "flu_like_visits", "total_visits") if c in raw.columns]
        if cols:
            p.weeks, p.raw = len(raw), True
            p.rows = raw.tail(5)[cols].rename(columns={"week_start": "week"}).reset_index(drop=True)
    except Exception:                        # noqa: BLE001  unreadable: the report already says so
        pass
    return p


def _date(d):
    try:
        return pd.Timestamp(d).strftime("%d %b %Y").lstrip("0")
    except (ValueError, TypeError):
        return str(d)


def preview_html(p):
    """File name, weeks, date range and the last 5 rows (latest highlighted)."""
    meta = [f"{p.weeks} {'row' if p.raw else 'week'}{'s' if p.weeks != 1 else ''}"] if p.weeks else []
    if p.first:
        meta.append(f"{_date(p.first)} to {_date(p.last)}")
    head = (f"<div class='fw-title din-fname' style='overflow-wrap:anywhere'>{esc(p.filename)}</div>"
            f"<div class='fw-small'>{' · '.join(meta)}</div>")
    if not len(p.rows):
        return head
    cell = "padding:9px 12px;text-align:{a}"
    rows = ""
    for i, r in p.rows.iterrows():
        latest = i == len(p.rows) - 1 and not p.raw
        style = f"background:{T.YELLOW};font-weight:700" if latest else ""
        week = esc(_date(r.get("week", "")))
        vals = [esc(str(r[c])) if c in r else "" for c in ("flu_like_visits", "total_visits")]
        rows += (f"<tr class='{'din-latest' if latest else 'din-row'}' style='{style}'>"
                 f"<td style='{cell.format(a='left')};border-radius:12px 0 0 12px'>{week}"
                 f"{' <span class=fw-small>latest</span>' if latest else ''}</td>"
                 f"<td style='{cell.format(a='right')}'>{vals[0]}</td>"
                 f"<td style='{cell.format(a='right')};border-radius:0 12px 12px 0'>{vals[1]}</td></tr>")
    return (head + "<table style='width:100%;border-collapse:separate;border-spacing:0 4px;font-size:15px;margin-top:12px'>"
            f"<tr style='color:{T.INK_SOFT};font-size:13px'><th style='{cell.format(a='left')}'>Week</th>"
            f"<th style='{cell.format(a='right')}'>Flu-like visits</th><th style='{cell.format(a='right')}'>Total visits</th></tr>"
            f"{rows}</table><div class='fw-small'>Last 5 rows of the file{', as written' if p.raw else ''}.</div>")


# ---------------------------------------------------------------- Step 2: check & learn

@dataclass
class RevealStep:
    title: str
    detail: str                    # plain text (already contains engine numbers)
    small: list = field(default_factory=list)    # extra small lines (e.g. warnings)
    visual: str = ""               # optional HTML (the history chart)


def _pct(x):
    return f"{x:.1f}%"


def history_svg(feat, weeks=104):
    """A small chart: the hospital's flu-like share (navy) with its normal (amber) and High (coral) lines."""
    d = feat.tail(weeks).reset_index(drop=True)
    sig = d["signal"]
    tops = [v for v in (sig.max(), d["high_thr"].max() if "high_thr" in d else None) if pd.notna(v)]
    top = max(tops) * 1.1 if tops else 1.0
    W, Hh, n = 560, 150, max(len(d) - 1, 1)

    def x(i):
        return 6 + i * (W - 12) / n

    def y(v):
        return Hh - 8 - (v / top) * (Hh - 16)

    def path(col):
        pts, out, pen = d[col], [], "M"
        for i, v in enumerate(pts):
            if pd.isna(v):
                pen = "M"
                continue
            out.append(f"{pen}{x(i):.1f},{y(v):.1f}")
            pen = "L"
        return " ".join(out)

    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {Hh}'>"]
    drawn = []
    for col, colour in (("epi_thr", T.AMBER_LINE), ("high_thr", T.CORAL)):
        if col in d and d[col].notna().any():
            drawn.append(col)
            parts.append(f"<path d='{path(col)}' fill='none' stroke='{colour}' stroke-width='2.5' stroke-dasharray='7 5'/>")
    parts.append(f"<path d='{path('signal')}' fill='none' stroke='{T.INK}' stroke-width='3' stroke-linejoin='round' "
                 f"stroke-linecap='round'/></svg>")
    keys = ["— your weekly flu-like share"]                   # only the lines actually drawn
    if "epi_thr" in drawn:
        keys.append(f"<span style='color:{T.AMBER_LINE}'>- - normal line</span>")
    if "high_thr" in drawn:
        keys.append(f"<span style='color:{T.CORAL}'>- - High line</span>")
    legend = f"<div class='fw-small' style='margin-top:4px'>{' · '.join(keys)} · last {len(d)} weeks</div>"
    alt = "Your weekly flu-like share" + (" with your normal and High lines" if drawn else "")
    return K.svg_img("".join(parts), alt, "width:100%") + legend


def reveal_steps(f, feat, series, report):
    """The five steps, each with real numbers from the engine's results for the open hospital."""
    obs = series[series["observed"].astype(bool)] if "observed" in series else series
    steps = [RevealStep("Reading your data",
                        f"{len(obs)} weeks, {_date(obs['week_start_date'].iloc[0])} to "
                        f"{_date(obs['week_start_date'].iloc[-1])}")]

    warns = report.warnings if report is not None else []
    n = len(warns)
    steps.append(RevealStep("Checking the data", "All checks passed" if not n else f"{n} warning{'s' if n != 1 else ''}",
                            [w.message for w in warns[:4]] + ([f"and {n - 4} more"] if n > 4 else [])))

    if f.lines_kind:
        note = ["Estimated lines: fewer than 3 past seasons, so they are set from all your quiet weeks."] \
            if f.lines_kind == "provisional" else []
        steps.append(RevealStep("Learning your normal", f"Normal line {_pct(f.epi)} · High line {_pct(f.high)}",
                                note, history_svg(feat) if feat is not None else ""))
    else:
        steps.append(RevealStep("Learning your normal", "Not enough history yet to set your lines",
                                [f.confidence_reason] if f.confidence_reason else [],
                                history_svg(feat) if feat is not None else ""))

    steps.append(RevealStep(f"Reading {len(H.FEATS)} clues", "recent trend, time of year, country-wide flu"))

    if f.status == "forecast":
        steps.append(RevealStep("Forecasting the next 2 weeks", "Done"))
    elif f.status == "not_enough_history":
        wk = H.weeks_until_next_season(int(series["yw"].iloc[-1]))
        steps.append(RevealStep("Forecasting the next 2 weeks", f"Not yet: add {wk} more weeks to unlock forecasts"))
    else:
        steps.append(RevealStep("Forecasting the next 2 weeks", f"Not yet: {f.confidence_reason}"))
    return steps


REVEAL_CSS = """
@keyframes din-in { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
@keyframes din-bar { from { width: 0; } to { width: 100%; } }
.din-anim .din-step, .din-anim .din-go { animation: din-in .35s ease both; }
.din-anim .din-bar-fill { animation: din-bar var(--din-total) linear both; }
.din-static .din-bar-fill { width: 100%; }
div.st-key-din_go_anim { animation: din-in .35s ease both; }
@media (prefers-reduced-motion: reduce) {
  .din-anim .din-step, .din-anim .din-go, .din-anim .din-bar-fill, div.st-key-din_go_anim
    { animation: none !important; opacity: 1 !important; width: 100%; }
  .din-anim .din-bar-fill { width: 100% !important; }
}
"""


def reveal_html(steps, animate):
    """The checklist + progress bar. animate=True: each step appears STEP_DELAY s after the last (CSS only:
    everything is already computed and sent once). animate=False: all steps ticked at once."""
    total = STEP_DELAY * len(steps)
    rows = []
    for i, s in enumerate(steps):
        small = "".join(f"<div class='fw-small' style='margin-top:2px'>{esc(m)}</div>" for m in s.small)
        visual = f"<div style='margin-top:12px;width:100%'>{s.visual}</div>" if s.visual else ""   # full card width
        rows.append(
            f"<div class='din-step' style='animation-delay:{i * STEP_DELAY:.1f}s;"
            f"background:{T.LILAC_SOFT};border-radius:18px;padding:14px 16px'>"
            f"<div style='display:flex;gap:14px;align-items:flex-start'>"
            f"<span style='flex:none;width:30px;height:30px;border-radius:50%;background:{T.INK};color:{T.MINT};"
            f"display:flex;align-items:center;justify-content:center;font-weight:800'>✓</span>"
            f"<div style='min-width:0;flex:1'><div style='font-size:16px;font-weight:700'>{esc(s.title)}</div>"
            f"<div style='font-size:15px;color:{T.INK_SOFT}'>{esc(s.detail)}</div>{small}</div></div>{visual}</div>")
    go_delay = f"div.st-key-din_go_anim {{ animation-delay: {total:.1f}s; }}"
    return (f"<style>{REVEAL_CSS}{go_delay}</style>"
            f"<div class='{'din-anim' if animate else 'din-static'}' style='--din-total:{total:.1f}s'>"
            f"<div style='display:flex;flex-direction:column;gap:10px'>{''.join(rows)}</div>"
            f"<div style='margin-top:18px;height:12px;border-radius:999px;background:{T.LILAC}'>"
            f"<div class='din-bar-fill' style='height:12px;border-radius:999px;background:{T.INK}'></div></div>"
            f"</div>")
