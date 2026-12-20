"""Prepare: what to get ready for the next 1-2 weeks (PHASE3_SPEC.md section 4).

    Row A:  [ HERO: +N flu visits vs a normal week, week toggle ]
    Row B:  [ Beds ] [ Staff ]
            [ Medicines and tests ] [ Vaccines ]
    Row C:  [ Your prep checklist ] [ Your numbers: 4-step question form with live preview ]
    Row D:  [ Download weekly brief ]

All numbers come from src/prepare.py (the hospital's own settings x the forecast). Planning estimates,
shown as ranges and as "extra vs a normal week", never as orders.
"""
import json
import math

import streamlit as st

import components as K
import guidance as G
import theme as T
import workspace_state as W
from src import demo as DEMO
from src import prepare as PR

ws = W.current()
f, bt, feat = W.results(ws) if ws is not None else (None, None, None)
series = ws.series() if ws is not None else None
report = ws.checks() if ws is not None else None
data_to = series["week_start_date"].iloc[-1] if series is not None else None
K.header("Prepare", ws, data_to)


# ---------------------------------------------------------------- "Your numbers": a 4-step question form
#
# The questions ask in counts (src/prepare.py QUESTIONS); settings.json keeps rates. Answers live in
# st.session_state[A_KEY] so they survive moving between steps (Streamlit forgets widgets that aren't drawn).
# Flags: demo = a demo hospital's own settings; example = "Fill with demo values", not edited since.
# Any edit clears both, so a pill is shown only while the numbers really are someone else's.

STEP_LABELS = {"Beds": "1 Beds", "Staff": "2 Staff", "Medicines and tests": "3 Medicines", "Vaccines": "4 Vaccines"}
STEP_RESOURCE = {"Beds": "beds", "Staff": "staff", "Medicines and tests": "medicines", "Vaccines": "vaccines"}


def _keys():
    slug = ws.path.name
    return f"answers::{slug}", f"answer_flags::{slug}", f"answers_src::{slug}"


def init_answers(settings):
    """Load the saved settings into the form once, and again whenever the saved file changes."""
    a_key, f_key, src_key = _keys()
    src = json.dumps([settings.values, settings.demo, settings.example], sort_keys=True)
    if st.session_state.get(src_key) != src:
        st.session_state[a_key] = PR.to_answers(settings.values)
        st.session_state[f_key] = {"demo": settings.demo, "example": settings.example}
        st.session_state[src_key] = src


def _edited(wkey, qkey):
    a_key, f_key, _ = _keys()
    st.session_state[a_key][qkey] = st.session_state[wkey]
    st.session_state[f_key] = {"demo": False, "example": False}        # your own number now


def _fill_demo():
    a_key, f_key, _ = _keys()
    demo_key = ws.profile.get("demo") or "general"            # a real hospital gets Demo General's examples
    st.session_state[a_key] = PR.to_answers(DEMO.DEMO_SETTINGS[demo_key])
    st.session_state[f_key] = {"demo": False, "example": True}


def _go(step_key, delta):
    i = PR.GROUPS.index(st.session_state[step_key]) + delta
    st.session_state[step_key] = PR.GROUPS[max(0, min(i, len(PR.GROUPS) - 1))]


def answers_to_values(answers):
    values, errors = PR.from_answers(answers)
    values.setdefault("shifts_per_day", PR.SHIFTS_PER_DAY_DEFAULT)
    clean, errs = PR.validate(values)
    return clean, {**errors, **errs}


def step_form(prefix):
    """The step pills, the current step's questions with +/- steppers, a live preview and the buttons."""
    a_key, f_key, _ = _keys()
    answers, flags = st.session_state[a_key], st.session_state[f_key]
    step_key = f"{prefix}_step::{ws.path.name}"
    st.session_state.setdefault(step_key, PR.GROUPS[0])
    st.segmented_control("Step", PR.GROUPS, key=step_key, format_func=STEP_LABELS.get, required=True,
                         label_visibility="collapsed")
    step = st.session_state[step_key]
    i = PR.GROUPS.index(step)
    st.html(f"<div class='fw-label' style='margin-top:4px'>Step {i + 1} of {len(PR.GROUPS)} · {step}</div>")

    for q in PR.QUESTIONS_BY_GROUP[step]:
        wkey = f"{prefix}::{ws.path.name}::{q.key}"
        v = answers.get(q.key)
        st.session_state[wkey] = None if v is None else min(max(float(v), q.lo), q.hi)
        st.number_input(q.text, min_value=float(q.lo), max_value=float(q.hi), value=None, step=float(q.step),
                        format="%g" if q.step < 1 else "%.0f", placeholder="not set", key=wkey,
                        on_change=_edited, args=(wkey, q.key))
        st.html(f"<div class='fw-small fw-hint'>{K.esc(q.hint)}</div>")

    # live preview: this step's card for next week, with the numbers exactly as typed (saved or not)
    values, errors = answers_to_values(answers)
    res = PR.plan_from(f, feat, PR.Settings(values))[1].resources[STEP_RESOURCE[step]]
    st.html(f"<div class='fw-preview'><span class='fw-label'>Next week</span><br>→ {K.esc(K.preview_line(res))}</div>")

    saved = PR.load_settings(ws)
    unsaved = (set(values) != set(saved.values)
               or any(not math.isclose(values[k], saved.values[k]) for k in values)
               or flags != {"demo": saved.demo, "example": saved.example})
    row = st.container(horizontal=True, vertical_alignment="center", key=f"{prefix}_steps_nav")
    with row:
        st.button("← Back", key=f"{prefix}_back", on_click=_go, args=(step_key, -1), disabled=i == 0)
        st.button("Next →", key=f"{prefix}_next", on_click=_go, args=(step_key, 1), disabled=i == len(PR.GROUPS) - 1)
        clicked = st.button("Save", type="primary", key=f"{prefix}_save")
        has_own = set(saved.values) - {"shifts_per_day"}                 # 3 shifts is pre-filled, not "saved"
        st.html(f"<span class='fw-small'>{'Not saved yet' if unsaved else 'Saved' if has_own else ''}</span>")
    st.button("Fill with demo values", key=f"{prefix}_fill", on_click=_fill_demo,
              help="Fills the form with example numbers. They stay labelled as examples until you change one.")
    if clicked:
        if errors:
            for e in errors.values():
                st.error(e)
        else:
            PR.save_settings(ws, values, demo=flags["demo"], example=flags["example"])
            st.rerun()


@st.dialog("Your numbers", width="large")
def settings_dialog():
    step_form("dlg")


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
init_answers(settings)
week_label = st.session_state.get("prep_week") or "Next week"
plan = plans[1 if week_label == "Next week" else 2]

# Row A: hero
head, mult, line, small = K.prepare_hero_text(plan)
b = T.BANDS[plan.band]
with st.container(key=f"phero_{plan.band}"):
    tags = K.pill(f"{week_label} · {K.week_range(plan.week_start)}", T.INK, "#FFFFFF")
    if K.settings_note(settings):
        tags += " " + K.pill(K.settings_note(settings), "#FFFFFF", T.INK)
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
                    st.session_state[f"dlg_step::{ws.path.name}"] = PR.BY_KEY[res.missing[0]].group   # first gap
                    settings_dialog()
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
    note = K.settings_note(PR.Settings({}, **st.session_state[_keys()[1]]))
    pill = (" " + K.pill(note, T.LILAC, T.LILAC_TEXT)) if note else ""
    st.html(f"<div style='display:flex;align-items:center;gap:10px;flex-wrap:wrap'>"
            f"<span class='fw-title' style='margin:0'>Your numbers</span>{pill}</div>"
            "<div class='fw-small'>Answer from your own records, four short steps. Leave a box empty if you "
            "don't know it yet. Every estimate on this page uses these.</div>")
    step_form("form")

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
