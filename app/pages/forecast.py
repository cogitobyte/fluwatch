"""Forecast (home): the bento screen (UI_SPEC_V4.md section 4).

    Row A:  [ HERO (tall) ]  [ ring | visits ]
                             [ sparkline     ]
    Row B:  [ why (dark), span 2 ] [ report card ] [ confidence ]
    Row C:  [ prep this week     ] [ your data health        ]

Other states use the same frame: no hospital open yet ("Start with your data", Demo General is one click),
not enough history (lilac hero + sparkline only), blocked data ("Your data needs a fix").
All numbers come from the engine (src/hospital.py) via workspace_state.results().
"""
import streamlit as st

import components as K
import guidance as G
import theme as T
import workspace_state as W

ws = W.current()
f, bt, feat = W.results(ws) if ws is not None else (None, None, None)
series = ws.series() if ws is not None else None
report = ws.checks() if ws is not None else None
K.header("Forecast", ws, series["week_start_date"].iloc[-1] if series is not None else None)


def go_to_your_data(tab=None):
    if tab:
        st.session_state.your_data_tab = tab
    st.switch_page("pages/your_data.py")


def spark_card():
    """Sparkline card, with 'Full history ->' opening the full chart in a dialog."""
    with st.container(key="wcard_spark"):
        a, b = st.columns([3, 1], vertical_alignment="center")
        a.html(f"<div class='fw-title'>{'Last 12 weeks + what' + chr(39) + 's next' if f.status == 'forecast' else 'Last 12 weeks'}</div>")
        with b, st.container(key="fullhist", horizontal=True, horizontal_alignment="right"):
            open_full = feat is not None and st.button("Full history →", key="btn_fullhist")
        st.html(K.sparkline(series, f))
    if open_full:
        full_history()


@st.dialog("Full history", width="large")
def full_history():
    st.plotly_chart(K.full_chart(feat, f, series), width="stretch", config={"displayModeBar": False})
    if bt is not None:
        st.markdown(f"**How FluWatch would have done for you.** {bt.headline}")
        strip = K.backtest_strip(bt)
        if strip is not None:
            st.plotly_chart(strip, width="stretch", config={"displayModeBar": False})
        st.caption(bt.model_note)


# ---------------------------------------------------------------- no hospital open yet
if ws is None:
    left, right = st.columns(2)
    with left, st.container(key="hero_lilac_start"):
        st.html(K.hero_message("Start with your data",
                               "Upload your hospital's weekly totals, or try a demo hospital first."))
        if st.button("Load Demo General Hospital", type="primary", key="start_demo_general"):
            W.load_demo("general")
            st.rerun()
        with st.container(horizontal=True):
            if st.button("Demo Urgent Care", key="start_demo_urgent"):
                W.load_demo("urgent")
                st.rerun()
            if st.button("Use my own data →", key="start_own"):
                go_to_your_data()
    with right:
        st.html("<div class='fw-card fw-tall'>"
                "<div class='fw-title'>What you'll get</div>"
                "<div class='fw-grid2' style='margin-top:18px'>"
                + "".join(f"<div style='background:{T.LILAC_SOFT};border-radius:16px;padding:14px 16px;font-size:15px'>"
                          f"<b>{t}</b><br><span class='fw-small'>{s}</span></div>" for t, s in [
                              ("Normal, Elevated or High", "for next week and the week after"),
                              ("Expected flu-like visits", "a range, for planning"),
                              ("Your own lines", "set from your hospital's past seasons"),
                              ("A report card", "how it would have done on your past weeks")])
                + "</div><div class='fw-small' style='margin-top:18px'>Weekly totals only, never patient data.</div>"
                "</div>")
    K.footer(None)
    st.stop()

# ---------------------------------------------------------------- blocked data / no data yet
if f.status == "not_enough_data" and (report is None or not report.ok):
    left, right = st.columns(2)
    blocked = report is not None
    with left, st.container(key="hero_fix" if blocked else "hero_lilac_nodata"):
        if blocked:
            n = len(report.blocking)
            st.html(K.hero_message("Your data needs a fix",
                                   f"{n} problem{'s' if n != 1 else ''} to fix before we can forecast.", tone="fix"))
        else:
            st.html(K.hero_message("Add your weekly data", "Upload a file or add weeks one by one."))
        if st.button("Go to Your data", type="primary", key="btn_fix_to_data"):
            go_to_your_data("Upload file")
    with right:
        if blocked:
            st.html("<div class='fw-card fw-tall'><div class='fw-title'>What to fix</div>"
                    "<div style='margin-top:16px'>" + K.check_rows(report) + "</div></div>")
    K.footer(ws)
    st.stop()

# ---------------------------------------------------------------- not enough history / recent weeks
if f.status != "forecast":
    left, right = st.columns(2)
    with left, st.container(key="hero_lilac_history"):
        if f.status == "not_enough_history":
            from src import hospital as H
            n = H.weeks_until_next_season(int(series["yw"].iloc[-1]))
            st.html(K.hero_message("Not enough history yet",
                                   f"Add {n} more weeks to unlock forecasts."))
            st.html(f"<div class='fw-small' style='margin-top:10px;max-width:440px'>Forecasts need one full earlier "
                    f"season to set your lines. Keep adding each week.</div>")
        else:
            st.html(K.hero_message("Not enough recent weeks", "The last 5 weeks must be complete to forecast."))
        if st.button("Add this week", type="primary", key="btn_history_add_week"):
            go_to_your_data("Add one week")
    with right:
        spark_card()
        if f.status == "not_enough_history":
            st.html(K.progress_card(len(series), n))
    K.footer(ws)
    st.stop()

# ---------------------------------------------------------------- the bento
h1, h2 = f.horizons
for note in f.notes:                                   # e.g. "Country-level data ends ... Add newer CDC files ..."
    if note not in f.confidence_reason:
        st.html(K.banner(note))

# Row A
a_left, a_right = st.columns(2)
with a_left:
    st.html(K.hero(f))
with a_right:
    r1, r2 = st.columns(2)
    r1.html(K.ring(h2.probabilities["High"]))
    r2.html(K.stat_card("Flu-like visits next week", f"{h1.visits_low}–{h1.visits_high}",
                        f"out of about {f.expected_total_visits:,} total visits"))
    spark_card()

# Row B
b1, b2, b3 = st.columns([2, 1, 1])
b1.html(K.why_card(K.why_chips(f, series)))
if bt is not None:
    b2.html(K.report_card(bt))
b3.html(K.confidence_card(f))

# Row C
c1, c2 = st.columns(2)
with c1, st.container(key="wcard_prep"):
    internal = K.DISPLAY_TO_INTERNAL
    tier = G.readiness_tier(internal[h1.band], internal[h2.band], h2.probabilities["High"])
    items = G.PREP_SHORT[tier]
    keys = [f"prep::{ws.path.name}::{tier}::{i}" for i in range(len(items))]
    done = sum(bool(st.session_state.get(k)) for k in keys)
    st.html(f"<div style='display:flex;justify-content:space-between;align-items:baseline'>"
            f"<span class='fw-title'>Your prep this week</span>"
            f"<span class='fw-small'>{done} of {len(items)} done</span></div>"
            f"<div class='fw-small'>{G.HEALTH_TEAM[tier]['title']}</div>")
    for k, text in zip(keys, items):
        st.checkbox(text, key=k)
    with st.container(key="prepare_link", horizontal=True, horizontal_alignment="right"):
        st.page_link("pages/prepare.py", label="See what to prepare →")
with c2, st.container(key="wcard_health"):
    chip, bg, fg = K.check_status(report)
    last = series["week_start_date"].iloc[-1]
    st.html(f"<div class='fw-title'>Your data</div>"
            f"<div style='margin:12px 0'>{K.pill('All checks passed' if chip == 'All good' else chip, bg, fg, extra='font-size:15px;padding:8px 16px')}</div>"
            f"<div style='font-size:15px;color:{T.INK_SOFT}'>{len(series)} weeks · last week {K.day(last)}</div>")
    with st.container(horizontal=True):
        if st.button("Add this week", type="primary", key="health_add"):
            go_to_your_data("Add one week")
        if st.button("Upload file", key="health_upload"):
            go_to_your_data("Upload file")

K.footer(ws)
