"""Prepare: what to get ready for the next 1-2 weeks (PHASE3_SPEC.md section 4).

    Row A:  [ HERO: +N flu visits vs a normal week, week toggle ]
    Row B:  [ Beds ] [ Staff ]
            [ Medicines and tests ] [ Vaccines ]
    Row C:  [ Your prep checklist ] [ Your numbers (settings) ]
    Row D:  [ Download weekly brief ]

All numbers come from src/prepare.py (the hospital's own settings x the forecast). Planning estimates,
shown as ranges and as "extra vs a normal week", never as orders.
"""
import streamlit as st

import components as K
import guidance as G
import theme as T
import workspace_state as W
from src import prepare as PR

ws = W.current()
f, bt, feat = W.results(ws) if ws is not None else (None, None, None)
series = ws.series() if ws is not None else None
report = ws.checks() if ws is not None else None
data_to = series["week_start_date"].iloc[-1] if series is not None else None
K.header("Prepare", ws, data_to)


def settings_inputs(groups, values, prefix):
    """Number inputs for the given setting groups; empty = not set. Returns {key: value or None}."""
    out = {}
    for g in groups:
        st.html(f"<div class='fw-label' style='margin-top:6px;color:{T.INK}'><b>{g}</b></div>")
        cols = st.columns(2)
        for i, s in enumerate(x for x in PR.SETTINGS if x.group == g):
            with cols[i % 2]:
                out[s.key] = st.number_input(
                    f"{s.label} ({s.unit})", min_value=float(s.lo), max_value=float(s.hi),
                    value=None if values.get(s.key) is None else float(values[s.key]),
                    step=1.0 if s.whole else 0.5, format="%.0f" if s.whole else "%g",
                    help=s.hint, placeholder="not set", key=f"{prefix}_{s.key}")
    return out


def save(new_values, settings):
    merged = {**settings.values, **{k: v for k, v in new_values.items()}}
    merged = {k: v for k, v in merged.items() if v is not None}
    errors = PR.save_settings(ws, merged, demo=False)
    for e in errors.values():
        st.error(e)
    return not errors


@st.dialog("Your numbers", width="large")
def settings_dialog(groups):
    settings = PR.load_settings(ws)
    st.html("<div class='fw-small'>Planning numbers from your own records. Leave a box empty if you don't know it yet.</div>")
    vals = settings_inputs(groups, settings.values, "dlg")
    if st.button("Save", type="primary", key="dlg_save") and save(vals, settings):
        st.rerun()


def go_to(page, tab=None):
    if tab:
        st.session_state.your_data_tab = tab
    st.switch_page(page)


# ---------------------------------------------------------------- no forecast: the same fallback heroes as Forecast
if ws is None:
    with st.container(key="hero_lilac_start"):
        st.html(K.hero_message("Start with your data",
                               "Prepare turns your forecast into staff, beds, vaccines and medicines to ready."))
        if st.button("Load Demo General Hospital", type="primary", key="p_start_demo_general"):
            W.load_demo("general")
            st.rerun()
    K.footer(None)
    st.stop()

if f.status != "forecast":
    blocked = report is None or not report.ok
    with st.container(key="hero_fix" if report is not None and not report.ok else "hero_lilac_prep"):
        if report is not None and not report.ok:
            n = len(report.blocking)
            st.html(K.hero_message("Your data needs a fix",
                                   f"{n} problem{'s' if n != 1 else ''} to fix before we can forecast or plan.", tone="fix"))
        elif report is None:
            st.html(K.hero_message("Add your weekly data", "Prepare needs a forecast first."))
        else:
            from src import hospital as H
            n = H.weeks_until_next_season(int(series["yw"].iloc[-1]))
            st.html(K.hero_message("Not enough history yet",
                                   f"Add {n} more weeks to unlock forecasts and your prep plan."))
        if st.button("Go to Your data", type="primary", key="p_btn_to_data"):
            go_to("pages/your_data.py", "Upload file" if blocked else "Add one week")
    K.footer(ws)
    st.stop()

# ---------------------------------------------------------------- the plan
settings = PR.load_settings(ws)
plans = PR.plan_from(f, feat, settings)
week_label = st.session_state.get("prep_week") or "Next week"
plan = plans[1 if week_label == "Next week" else 2]

# Row A: hero
head, mult, line, small = K.prepare_hero_text(plan)
b = T.BANDS[plan.band]
with st.container(key=f"phero_{plan.band}"):
    tags = K.pill(f"{week_label} · {K.week_range(plan.week_start)}", T.INK, "#FFFFFF")
    if settings.demo:
        tags += " " + K.pill("Demo settings: replace with yours", "#FFFFFF", T.INK)
    st.html(f"<div style='display:flex;gap:8px;flex-wrap:wrap'>{tags}</div>")
    st.segmented_control("Week", ["Next week", "Week after"], key="prep_week", default="Next week",
                         label_visibility="collapsed", required=True)
    st.html(f"<div class='fw-display' style='font-weight:800;font-size:clamp(44px,6vw,72px);line-height:0.95;"
            f"letter-spacing:-0.04em;color:{T.INK if plan.band != 'Normal' else b['text']}'>{head}</div>"
            + (f"<div class='fw-display' style='font-weight:700;font-size:22px;letter-spacing:-0.02em;margin-top:8px;"
               f"color:{T.INK}'>{mult}</div>" if mult else "")
            + f"<div style='font-size:19px;font-weight:500;margin-top:14px;color:{b['text']}'>{line}</div>"
            f"<div style='font-size:14px;margin-top:6px;color:{b['text']};opacity:0.85'>{small}</div>")

# Row B: the four resource cards (2 x 2)
order = ["beds", "staff", "medicines", "vaccines"]
for row in (order[:2], order[2:]):
    cols = st.columns(2)
    for col, key in zip(cols, row):
        res = plan.resources[key]
        with col, st.container(key=f"wcard_res_{key}"):
            st.html(K.card_head(res))
            if not res.ready:
                st.html("<div class='fw-display' style='font-weight:700;font-size:22px;letter-spacing:-0.02em;"
                        "margin-top:14px'>Add your numbers to see this</div>"
                        "<div class='fw-small'>Needs: "
                        + ", ".join(PR.BY_KEY[k].label[0].lower() + PR.BY_KEY[k].label[1:] for k in res.missing)
                        + ".</div>")
                if st.button("Add your numbers", type="primary", key=f"add_{key}"):
                    settings_dialog(K.RESOURCE_SETTINGS_GROUPS[key])
                continue
            st.html(K.resource_body(res))
            with st.expander("How we got this"):
                st.html("<div style='display:flex;flex-direction:column;gap:6px;font-size:14px'>"
                        + "".join(f"<div>{K.esc(h)}</div>" for h in res.how) + "</div>")

# Row C: checklist with numbers + settings
c1, c2 = st.columns(2)
internal = K.DISPLAY_TO_INTERNAL
h1, h2 = f.horizons
tier = G.readiness_tier(internal[h1.band], internal[h2.band], h2.probabilities["High"])
items = G.PREP_SHORT[tier]
numbers = [K.checklist_number(G.PREP_RESOURCE.get(t), plans[1]) for t in items]
with c1, st.container(key="wcard_prep"):
    keys = [f"prep::{ws.path.name}::{tier}::{i}" for i in range(len(items))]       # same state as Forecast
    done = sum(bool(st.session_state.get(k)) for k in keys)
    st.html(f"<div style='display:flex;justify-content:space-between;align-items:baseline'>"
            f"<span class='fw-title'>Your prep checklist</span>"
            f"<span class='fw-small'>{done} of {len(items)} done</span></div>"
            f"<div class='fw-small'>{G.HEALTH_TEAM[tier]['title']} · numbers for next week</div>")
    for k, text, n in zip(keys, items, numbers):
        st.checkbox(f"{text}: {n}" if n else text, key=k)
with c2, st.container(key="wcard_settings"):
    pill = (" " + K.pill("Demo settings: replace with yours", T.LILAC, T.LILAC_TEXT)) if settings.demo else ""
    st.html(f"<div style='display:flex;align-items:center;gap:10px;flex-wrap:wrap'>"
            f"<span class='fw-title' style='margin:0'>Your numbers</span>{pill}</div>"
            "<div class='fw-small'>From your own records. Every estimate on this page uses these.</div>")
    with st.form("settings_form", border=False):
        tabs = st.tabs(PR.GROUPS)
        vals = {}
        for tab, g in zip(tabs, PR.GROUPS):
            with tab:
                vals.update(settings_inputs([g], settings.values, "form"))
        if st.form_submit_button("Save", type="primary") and save(vals, settings):
            st.rerun()

# Row D: weekly brief
with st.container(key="wcard_brief"):
    a, b_ = st.columns([3, 1], vertical_alignment="center")
    a.html("<div class='fw-title'>Weekly brief</div>"
           "<div class='fw-small'>One page with the outlook, what to ready and your checklist. Open it and print to PDF.</div>")
    brief = K.weekly_brief(ws, f, plans, G.HEALTH_TEAM[tier]["title"], list(zip(items, numbers)), data_to)
    with b_:
        st.download_button("Download weekly brief", brief.encode("utf-8"),
                           f"fluwatch_brief_{ws.path.name}_{data_to}.html", "text/html", type="primary",
                           key="dl_brief")

K.footer(ws)
