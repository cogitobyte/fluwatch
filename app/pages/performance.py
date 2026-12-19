"""Model performance: can we trust these forecasts?

Headline -> comparison bars (1 | 2 weeks) -> accuracy vs warning time -> season replay.
All numbers come from final_test_results.csv and test_predictions.csv (locked test seasons 2023-24 to 2025-26).
"""
import time

import pandas as pd
import streamlit as st

import charts as C
import data as D
import style as UI

results = D.load_results()
test = D.load_test()
MODELS = {"Gradient boosting": "Gradient boosting (FluWatch)", "Persistence": "Persistence (copy this week)",
          "Seasonal naive": "Seasonal naive (same week last year)"}

# ---------------------------------------------------------------------------
# 1-3. Headline, comparison bars, accuracy vs warning time
# ---------------------------------------------------------------------------
if results is None or results.empty:
    with st.container(key="card_nores"):
        st.html("<div class='fw-section'>No performance results yet</div>"
                "<div class='fw-muted'>Run <code>python run.py</code> to create final_test_results.csv.</div>")
else:
    r1 = results[results["horizon"] == 1].set_index("model")
    if {"Gradient boosting", "Persistence"} <= set(r1.index):
        gb, pers = r1.loc["Gradient boosting"], r1.loc["Persistence"]
        with st.container(key="card_headline"):
            st.html(f"<div class='fw-big' style='font-size:28px'>Caught <b>{int(gb['turns_caught'])} of "
                    f"{int(gb['turns_total'])}</b> jumps into High one week early, where copying last week caught "
                    f"<b>{int(pers['turns_caught'])}</b>.</div><div class='fw-muted' style='margin-top:8px'>"
                    "Tested on three flu seasons (2023–24 to 2025–26) that the model never saw during training.</div>")

    left, right = st.columns([1.6, 1], gap="medium")
    with left:
        with st.container(key="card_bars"):
            h_label = st.segmented_control("Forecast horizon", ["1 week ahead", "2 weeks ahead"],
                                           default="1 week ahead", key="perf_h") or "1 week ahead"
            h = 1 if h_label.startswith("1") else 2
            df = results[(results["horizon"] == h) & results["model"].isin(MODELS)].copy()
            df["label"] = df["model"].map(MODELS)
            df["model"] = pd.Categorical(df["model"], list(MODELS), ordered=True)
            df = df.sort_values("model")
            best = df.loc[df["model"] == "Gradient boosting", "macro_F1"]
            base = df.loc[df["model"] == "Persistence", "macro_F1"]
            if not best.empty and not base.empty:
                st.html(f"<div class='fw-section'>FluWatch beats both simple baselines {h_label}</div>"
                        f"<div class='fw-muted'>Macro-F1 {best.iloc[0]:.3f} vs {base.iloc[0]:.3f} for copying this "
                        "week. Macro-F1 averages how well Low, Medium and High are each predicted.</div>")
            UI.show(C.f1_bars(df), key="f1bars")
            with st.expander("Full results table"):
                full = results[results["horizon"] == h].rename(columns={
                    "model": "Model", "macro_F1": "Macro-F1", "High_recall": "High recall",
                    "turns_caught": "Band changes caught", "turns_total": "Band changes",
                    "false_alarms": "False High alarms"}).drop(columns="horizon")
                st.dataframe(full, hide_index=True, width="stretch")
    with right:
        with st.container(key="card_horizon"):
            gb_rows = results[results["model"] == "Gradient boosting"].set_index("horizon")["macro_F1"]
            st.html("<div class='fw-section'>The further ahead, the less certain</div>"
                    "<div class='fw-muted'>FluWatch macro-F1 by warning time.</div>")
            if {1, 2} <= set(gb_rows.index):
                UI.show(C.horizon_line(gb_rows.loc[1], gb_rows.loc[2]), key="hline")

# ---------------------------------------------------------------------------
# 4. Season replay: week slider + Play (redraws a normal map each step)
# ---------------------------------------------------------------------------
def replay(test):
    t1 = test[test["horizon"] == 1].copy()
    # "date" is the week the forecast was MADE; "actual" is one week later -> show by the forecast week
    t1["target_week"] = t1["date"] + pd.Timedelta(weeks=1)
    t1 = t1[t1["actual"].isin(D.BANDS) & t1["predicted"].isin(D.BANDS)]
    seasons = sorted(t1["season"].dropna().unique())
    c1, c2, c3 = st.columns([1, 3, 0.8], vertical_alignment="bottom")
    season = c1.selectbox("Season", seasons, index=seasons.index("2024-25") if "2024-25" in seasons else 0,
                          key="perf_season")
    ts = t1[t1["season"] == season]
    weeks = sorted(ts["target_week"].unique())
    # open on the busiest week of the season (most states forecast High, then Medium)
    score = (ts.assign(hi=ts["predicted"].eq("High"), med=ts["predicted"].eq("Medium"))
             .groupby("target_week")[["hi", "med"]].sum())
    busiest = score.sort_values(["hi", "med"], ascending=False).index[0] if not score.empty else weeks[0]
    week = c2.select_slider("Week", options=weeks, value=busiest, format_func=lambda w: D.fdate(pd.Timestamp(w)),
                            key=f"perf_week_{season}")
    play = c3.button("Play", icon=":material/play_arrow:", width="stretch")

    map_col, rec_col = st.columns([1.7, 1], gap="medium")
    with map_col:
        counter = st.empty()
        canvas = st.empty()

    def draw(w, i):
        wk = ts[ts["target_week"] == w]
        right = int((wk["actual"] == wk["predicted"]).sum())
        counter.html(f"<div class='fw-muted'>Week of <b>{D.fdate(pd.Timestamp(w))}</b> · {right} of {len(wk)} "
                     "states right</div>")
        canvas.plotly_chart(C.replay_map_figure(wk, height=400), theme=None, width="stretch",
                            config={"displayModeBar": False}, key=f"replay_{season}_{i}")

    start = weeks.index(week) if week in weeks else 0

    # the selected state's record this season
    with rec_col:
        state = st.session_state.active_state
        s = ts[ts["state"] == state].sort_values("target_week")
        if s.empty:
            st.html(f"<div class='fw-section'>{state}</div><div class='fw-muted'>No test forecasts for this "
                    "area in this season.</div>")
        else:
            right = int((s["actual"] == s["predicted"]).sum())
            st.html(f"<div class='fw-label'>{state}, {season}</div><div class='fw-big' style='font-size:34px'>"
                    f"{right} / {len(s)}</div><div class='fw-muted'>weeks right, one week ahead</div>")
            UI.show(C.record_strips(s), key=f"strip_{season}")
            st.html("<div class='fw-muted'>Top: actual level. Bottom: forecast made a week earlier. "
                    "Dots mark the misses.</div>")

    if play:
        for i in range(start, len(weeks)):
            draw(weeks[i], i)
            time.sleep(0.4)
    else:
        draw(week, start)


with st.container(key="card_replay"):
    st.html("<div class='fw-section'>Season replay</div><div class='fw-muted'>Each week's 1-week-ahead forecast on "
            "the map, coloured by the predicted level. Press Play to step through the season.</div>")
    if test is None or test.empty:
        st.html("<div class='fw-muted'>No test forecasts found (test_predictions.csv).</div>")
    else:
        replay(test)
