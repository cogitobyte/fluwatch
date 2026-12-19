"""Hospital forecast: set up -> add weekly totals -> data check -> forecast -> chart -> backtest.

A basic, functional screen for the Phase 2 engine (src/hospital.py). The polished design comes in Phase 4.
Rules: band names Normal / Elevated / High; no region names anywhere; the national signal is called the
"country-level flu signal".
"""
import sys
from datetime import date
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src import config as C            # noqa: E402
from src import demo as DM             # noqa: E402
from src import hospital as H          # noqa: E402

import style as UI                      # noqa: E402

INTERNAL = {v: k for k, v in H.DISPLAY.items()}          # Normal -> Low, for the colour helpers


def chip(display_band):
    return UI.chip(INTERNAL.get(display_band), display_band)


@st.cache_data(show_spinner=False)
def run_engine(path, stamp):
    """Forecast + backtest for a workspace; recomputed only when its data changes (stamp = file times)."""
    ws = H.Workspace(path)
    f = H.forecast_hospital(ws)
    b = H.backtest_hospital(ws) if f.status == "forecast" else None
    feat = None
    series = ws.series()
    if series is not None and ws.checks().ok:
        feat, _ = H.prepare(series, ws.national(int(series["yw"].iloc[-1])))
    return f, b, feat


def stamp(ws):
    return tuple((ws.path / n).stat().st_mtime if (ws.path / n).exists() else 0 for n in ("weekly.csv", "checks.json"))


# ---------------------------------------------------------------- 1. set up
st.caption("Upload your hospital's weekly totals and FluWatch checks them, sets your own epidemic and High lines, "
           "forecasts the next 1-2 weeks and shows how it would have done on your past seasons. "
           "Weekly totals only: no patient data.")

with st.container(border=True):
    st.markdown("**1. Your hospital**")
    c1, c2 = st.columns(2)
    with c1:
        with st.form("open_ws", border=False):
            name = st.text_input("Hospital name", placeholder="e.g. City General Hospital")
            if st.form_submit_button("Open or create workspace") and name.strip():
                ws = H.Workspace.create(name.strip())
                st.session_state.hospital_slug, st.session_state.hospital_name = ws.path.name, ws.name
                st.rerun()
    with c2:
        demos = {d["name"]: k for k, d in DM.DEMOS.items()}
        pick = st.selectbox("Or try a demo hospital", list(demos))
        if st.button("Load demo hospital"):
            ws = DM.load_demo(demos[pick])
            st.session_state.hospital_slug, st.session_state.hospital_name = ws.path.name, ws.name
            st.rerun()

slug = st.session_state.get("hospital_slug")
if not slug or not (C.HOSPITALS_DIR / slug / "profile.json").exists():
    st.info("Enter your hospital's name, or load a demo hospital, to begin.")
    st.stop()
ws = H.Workspace.open(slug)
if ws.is_demo:
    st.info(DM.DEMO_UI_NOTE)

# ---------------------------------------------------------------- 2. add data
with st.expander("**2. Add weekly data**", expanded=ws.series() is None):
    st.markdown("Columns: `week_start` (date, e.g. 2026-01-04), `flu_like_visits` (whole number), "
                "`total_visits` (whole number above 0). One row per week. CSV or Excel.")
    st.download_button("Download the template", (C.TEMPLATES_DIR / "hospital_weekly_template.csv").read_bytes(),
                       "hospital_weekly_template.csv", "text/csv")
    up = st.file_uploader("Upload weekly totals", type=["csv", "xlsx"])
    if up is not None and st.button("Check and save this file"):
        ws.upload(up.getvalue(), up.name)
        st.rerun()
    with st.form("one_week"):
        st.markdown("Add one week")
        a, b, c = st.columns(3)
        wk = a.date_input("Week starting", value=date.today())
        fl = b.number_input("Flu-like visits", min_value=0, step=1)
        tot = c.number_input("Total visits", min_value=0, step=1)
        if st.form_submit_button("Add this week"):
            ws.add_week(wk.isoformat(), int(fl), int(tot))
            st.rerun()

report = ws.checks()
if report is None:
    st.stop()

# ---------------------------------------------------------------- 3. data check report
st.markdown("### Data check")
if report.ok and not report.warnings:
    st.success("All checks passed.")
for item in report.blocking:
    st.error(item.message + (f"  \nWeeks: {', '.join(item.weeks[:8])}{' ...' if len(item.weeks) > 8 else ''}"
                             if item.weeks else ""))
for item in report.warnings:
    st.warning(item.message + (f"  \nWeeks: {', '.join(item.weeks[:8])}{' ...' if len(item.weeks) > 8 else ''}"
                               if item.weeks else ""))
if not report.ok:
    st.info("No forecast until the problems in red are fixed. Upload a corrected file.")
    st.stop()

with st.spinner("Forecasting..."):
    f, bt, feat = run_engine(str(ws.path), stamp(ws))

# ---------------------------------------------------------------- 4. forecast card
st.markdown("### Forecast")
kind = {"High": "live", "Reduced": "demo", "Low": "demo"}.get(f.confidence, "")
st.html(f"<div>Confidence: {UI.pill(f.confidence, kind)} <span class='fw-muted'>{escape(f.confidence_reason)}</span></div>")
if f.status != "forecast":
    st.warning(f.confidence_reason)
else:
    st.html(f"<div class='fw-muted'>Latest week: {f.latest_week} · flu-like share {f.latest_signal:.2f}% · "
            f"now {chip(f.band_now)}</div>")
    cols = st.columns(2)
    for col, hz in zip(cols, f.horizons):
        with col, st.container(border=True):
            when = "Next week" if hz.h == 1 else "In 2 weeks"
            st.html(f"<div class='fw-muted'>{when} (week of {hz.week_start})</div>"
                    f"<div style='font-size:1.4rem;margin:6px 0'>{chip(hz.band)} "
                    f"<b>{100 * hz.chance:.0f}%</b> chance</div>"
                    f"<div>Expected flu-like visits: <b>{hz.visits_low}–{hz.visits_high}</b> "
                    f"(probability-weighted about {hz.visits_mid}), assuming about {f.expected_total_visits:,} "
                    "total visits</div>")
            p = hz.probabilities
            st.html(UI.chance_bar(p["Normal"], p["Elevated"], p["High"], names=H.DISPLAY))
    st.markdown(f"**Why:** {f.why}")
    for n in f.notes:
        st.info(n)

# ---------------------------------------------------------------- 5. chart
if feat is not None:
    st.markdown("### Your weekly flu-like share")
    d = feat.tail(104).copy()
    d["date"] = pd.to_datetime(d["week_start_date"])
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d["date"], y=d["signal"], mode="lines+markers", name="Flu-like share (%)",
                             line=dict(color=UI.ILI_LINE, width=2), marker=dict(size=5, color=UI.ILI_LINE)))
    imp = d[d["imputed"].astype(bool)]
    if len(imp):
        fig.add_trace(go.Scatter(x=imp["date"], y=imp["signal"], mode="markers", name="Estimated week",
                                 marker=dict(size=9, color="white", line=dict(color=UI.ILI_LINE, width=2))))
    label = {"own": "own", "provisional": "provisional, estimated"}
    for col, colour, title in (("epi_thr", UI.EPI_LINE, "Epidemic line"), ("high_thr", UI.HIGH_LINE, "High line")):
        for kind_, g in d.groupby("lines_kind", dropna=True):
            g = d[d["lines_kind"] == kind_]
            fig.add_trace(go.Scatter(x=g["date"], y=g[col], mode="lines", line_shape="hv",
                                     name=f"{title} ({label.get(kind_, kind_)})",
                                     line=dict(color=colour, width=2, dash="dash" if kind_ == "provisional" else "solid")))
    if f.lines_kind == "provisional":                        # own past peaks, for reference only
        s = ws.series()
        peaks = s[s["season"] < s["season"].iloc[-1]].loc[lambda x: x.groupby("season")["signal"].idxmax().values]
        fig.add_trace(go.Scatter(x=pd.to_datetime(peaks["week_start_date"]), y=peaks["signal"], mode="markers",
                                 name="Your past peak (reference only)",
                                 marker=dict(symbol="triangle-up", size=11, color=UI.HIGH_LINE)))
    for hz in f.horizons:                                    # the forecast weeks, shaded in the band colour
        start = pd.Timestamp(hz.week_start)
        fig.add_vrect(x0=start, x1=start + pd.Timedelta(days=7), line_width=0,
                      fillcolor=UI.rgba(UI.band_style(INTERNAL[hz.band])["fill"], 0.55),
                      annotation_text=f"{'+1' if hz.h == 1 else '+2'} wk: {hz.band}", annotation_position="top left")
    UI.style_fig(fig, height=400, legend=True)
    fig.update_yaxes(title="% of visits that are flu-like", rangemode="tozero")
    UI.show(fig)

# ---------------------------------------------------------------- 6. backtest
if bt is not None:
    st.markdown("### How would FluWatch have done for you?")
    st.markdown(bt.headline)
    st.caption(bt.model_note)
    tl = bt.timeline.tail(78)
    if len(tl):
        z = [[H.ORDER[INTERNAL[b]] for b in tl["band"]], [H.ORDER[INTERNAL[b]] for b in tl["forecast_1wk_before"]]]
        colours = [UI.BAND[b]["fill"] for b in ("Low", "Medium", "High")]
        strip = go.Figure(go.Heatmap(
            z=z, x=pd.to_datetime(tl["week_start_date"]), y=["What happened", "Forecast 1 week before"],
            zmin=0, zmax=2, showscale=False, xgap=1, ygap=4,
            colorscale=[[0, colours[0]], [0.33, colours[0]], [0.34, colours[1]], [0.66, colours[1]],
                        [0.67, colours[2]], [1, colours[2]]],
            customdata=[tl["band"], tl["forecast_1wk_before"]], hovertemplate="%{x|%d %b %Y}: %{customdata}<extra></extra>"))
        UI.style_fig(strip, height=150)
        UI.show(strip)
        st.caption("Colours: " + " · ".join(f"{H.DISPLAY[b]}" for b in ("Low", "Medium", "High"))
                   + " (light blue · amber · dark orange).")
