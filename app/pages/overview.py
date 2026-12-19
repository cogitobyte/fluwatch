"""Overview: what's coming in my service area, and what should we do?

KPI row -> hero card (forecast strip) -> chance bar -> trend chart -> Facility or Public card.
"""
import streamlit as st

import charts as C
import data as D
import guidance as G
import state as S
import style as UI

pred = D.load_predictions()
history = D.load_history()
state = st.session_state.active_state
row = pred[pred["state"] == state].iloc[0]
hist = None if history is None else history[history["state"] == state]

now, h1, h2 = (D.band_or_none(row[c]) for c in ("band_now", "pred_h1", "pred_h2"))
p_h1 = D.band_prob_h1(row, h1)
trend = D.trend_word(row, hist)
tier = G.readiness_tier(row["pred_h1"], row["pred_h2"], row["p_high_h2"], watch=S.threshold())
open_drafts = sum(1 for a in st.session_state.alert_log if a["status"] == "Draft")

# ---------------------------------------------------------------------------
# 0. KPI row: all about the service area
# ---------------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)
k1.html(UI.kpi("Current level", UI.chip(now), D.position_words(now)))
k2.html(UI.kpi("Next-week outlook", UI.chip(h1), f"{D.pct(p_h1)} likely"))
k3.html(UI.kpi("Chance of High in 2 weeks", D.pct(row["p_high_h2"]),
               G.chance_in_words(row["p_high_h2"]) if not D.is_missing(row["p_high_h2"]) else ""))
with k4.container(key="kpi_alerts"):     # same look as the other KPI cards, plus an in-app link
    st.html(f"<div class='lbl'>Open alert drafts</div><div class='val'>{open_drafts}</div>")
    st.page_link("pages/alerts.py", label="Open alerts", icon=":material/arrow_forward:")

# ---------------------------------------------------------------------------
# 1. Hero card + 2. chance bar
# ---------------------------------------------------------------------------
with st.container(key="card_hero"):
    st.html(f"<div class='fw-hero'>{state}<span class='sep'>·</span>{now or 'n/a'}"
            f"<span class='sep'>·</span>{trend}</div>")
    st.html(UI.strip([
        UI.tile("Now", now, f"Data through {D.fdate(row['date'])}"),
        UI.tile("Next week", h1, f"{D.pct(p_h1)} likely", forecast=True),
        UI.tile("In 2 weeks", h2, f"{D.pct(row['p_high_h2'])} chance of High", forecast=True),
    ]))
    why = row["why"] if isinstance(row["why"], str) and row["why"].strip() else "No explanation available for this week."
    st.html(f"<div class='fw-why'>{why[0].upper() + why[1:]}</div>")
    st.html(f"<div class='fw-muted'>%ILI {D.num(row['ili'], '%')} of doctor visits · epidemic line "
            f"{D.num(row['epi_thr'])} · High line {D.num(row['high_thr'])} · data through {D.fdate(row['date'])}</div>")
    if row["stale"]:
        st.html(f"<div class='fw-note'>{state} hasn't reported since {D.fdate(row['date'])}, "
                "so the forecast uses older data.</div>")
    st.html("<div class='fw-label' style='margin-top:18px'>Chance of each level next week</div>"
            + UI.chance_bar(D.band_prob_h1(row, "Low"), D.band_prob_h1(row, "Medium"), D.band_prob_h1(row, "High")))

# ---------------------------------------------------------------------------
# 3. Trend chart: last 52 weeks + 2 forecast weeks
# ---------------------------------------------------------------------------
with st.container(key="card_trend"):
    fig = None if hist is None or hist.empty else C.trend_figure(hist, row)
    if fig is None:
        st.html("<div class='fw-section'>Last 52 weeks</div>"
                f"<div class='fw-muted'>No weekly history is available for {state}.</div>")
    else:
        st.html(f"<div class='fw-section'>Activity is {D.position_words(now)} and {trend}</div>"
                f"<div class='fw-muted'>Last 52 weeks of %ILI. The hatched boxes on the right show the "
                f"forecast band: {h1 or 'n/a'} next week, {h2 or 'n/a'} in 2 weeks. Hollow points mark "
                "weeks where reporting looks incomplete or unusual (hover for details).</div>")
        UI.show(fig, key="trend")

# ---------------------------------------------------------------------------
# 4. View card: Facility (actions) or Public (notice)
# ---------------------------------------------------------------------------
if tier is None:
    with st.container(key="card_view"):
        st.html("<div class='fw-section'>Recommended actions this week</div>"
                f"<div class='fw-muted'>There is no forecast for {state} this week, so no actions are suggested.</div>")

elif st.session_state.view == "Facility":
    block = G.HEALTH_TEAM[tier]
    with st.container(key="card_view"):
        st.html(f"<div class='fw-label'>Recommended actions this week</div>"
                f"<div class='fw-big'>{UI.chip(G.TIER_BAND[tier], G.TIER_NAMES[tier])} "
                f"<span style='margin-left:6px'>{block['title']}</span></div>")
        if tier == G.WATCH:
            st.html(f"<div class='fw-muted' style='margin-top:6px'>{G.chance_in_words(row['p_high_h2']).capitalize()} "
                    f"chance of High in 2 weeks ({D.pct(row['p_high_h2'])}), at or above your watch threshold of "
                    f"{st.session_state.threshold_pct}%.</div>")
        done = 0
        for i, action in enumerate(block["actions"]):
            ticked = st.checkbox(action, **S.bind_tick(f"{state}|{tier}|{i}"))
            done += bool(ticked)
        st.html(f"<div class='fw-muted'>{done} of {len(block['actions'])} done</div>")
        if st.button("Draft an alert →", type="primary"):
            st.session_state.alert_prefill = [state]
            st.switch_page("pages/alerts.py")
        st.html(UI.sources_line([G.SOURCES[k] for k in G.FACILITY_SOURCES]))

else:  # Public
    chance = G.chance_in_words(row["p_high_h2"])
    outlook = G.PUBLIC_OUTLOOK[tier].format(state=state, chance=chance)
    with st.container(key="card_view"):
        st.html(f"<div class='fw-notice'><div class='kicker'>Public health notice · {state} · "
                f"week of {D.fdate(row['date'])}</div><div class='fw-big' style='margin-top:6px'>{outlook}</div></div>")
        tips = "".join(f"<li>{t}</li>" for t in G.PREVENTION_TIPS)
        st.html(f"<div class='fw-label' style='margin-top:16px'>How to protect yourself and others</div>"
                f"<ul style='margin:0 0 0 18px;padding:0;font-size:15px;line-height:1.8'>{tips}</ul>")
        st.html(f"<div class='fw-note'><b>When to see a doctor.</b> {G.WHEN_TO_SEE_DOCTOR} "
                f"{UI.link(G.SOURCES['symptoms'])}</div>")
        st.html(UI.sources_line([G.SOURCES[k] for k in G.PUBLIC_SOURCES]))
        notice = (f"{outlook}\n\n" + "\n".join(f"- {t}" for t in G.PREVENTION_TIPS)
                  + f"\n\nWhen to see a doctor: {G.WHEN_TO_SEE_DOCTOR}\nSource: {G.SOURCES['prevention'][1]}")
        with st.expander("Copy notice text"):
            st.code(notice, language=None, wrap_lines=True)
