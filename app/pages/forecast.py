"""Forecast (home): the bento screen (UI_SPEC_V4.md section 4).

    Row A:  [ HERO (2/3): band, date + confidence pills, 3 tiles ] [ ring   ]
                                                                    [ visits ]
    Row B:  [ why (dark), 2/3 ] [ track record, 1/3: one line + Details ]
    Row C:  [ last 12 weeks + what's next (full width) ]
    Row D:                                         [ See what to prepare -> ]
The data status is a pill in the top bar (components.data_pill); the checklist is on Prepare.

Other states use the same frame: no hospital open yet ("Start with your data", Demo General is one click),
not enough history (lilac hero + sparkline only), blocked data ("Your data needs a fix").
All numbers come from the engine (src/hospital.py) via workspace_state.results().
"""
import streamlit as st

import components as K
import data_in as DI
import theme as T
import workspace_state as W

ws = W.current()
f, bt, feat = W.results(ws) if ws is not None else (None, None, None)
series = ws.series() if ws is not None else None
report = ws.checks() if ws is not None else None
K.header("Forecast", ws, series["week_start_date"].iloc[-1] if series is not None else None)
K.step_bar(3, ws, f)


def go_to_your_data(tab=None):
    """The data now comes in through Step 1 (the Your data page is gone)."""
    DI.open_step1(tab="Add one week" if tab == "Add one week" else None)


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


# ---------------------------------------------------------------- no hospital open (link, bookmark, refresh)
if ws is None:
    left, right = st.columns(2)
    with left:
        DI.no_hospital_card("start")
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
        if st.button("Go to Upload", type="primary", key="btn_fix_to_data"):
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
a_left, a_right = st.columns([2, 1])
with a_left:
    st.html(K.hero(f))
with a_right:
    st.html(K.ring(h2.probabilities["High"]))
    st.html(K.stat_card("Flu-like visits next week", f"{h1.visits_low}–{h1.visits_high}",
                        f"out of about {f.expected_total_visits:,} total visits"))

# Row B
b1, b2 = st.columns([2, 1])
b1.html(K.why_card(K.why_chips(f, series)))
with b2, st.container(key="mcard_track"):
    big, sub_line, details = K.track_record(bt)
    st.html(f"<div class='fw-title'>Track record</div>"
            f"<div class='fw-display' style='font-weight:800;font-size:26px;line-height:1.1;letter-spacing:-0.03em;"
            f"margin-top:12px'>{big}</div>"
            + (f"<div class='fw-small' style='color:{T.BANDS['Normal']['text']};margin-top:6px'>{sub_line}</div>"
               if sub_line else ""))
    with st.expander("Details"):
        st.html((f"<div style='font-size:14px'>{K.esc(details)}</div>" if details else "")
                + f"<div style='font-size:14px;margin-top:8px'><b>{K.esc(f.confidence)} confidence.</b> "
                  f"{K.esc(f.confidence_reason)}</div>")

# Row C
spark_card()

# Row D
with st.container(key="forecast_next", horizontal=True, horizontal_alignment="right"):
    if st.button("See what to prepare →", type="primary", key="btn_to_prepare"):
        st.switch_page("pages/prepare.py")

K.footer(ws)
