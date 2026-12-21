"""Prepare: what to get ready for the next 1-2 weeks (PHASE3_SPEC.md section 4).

    Row A:  [ HERO: settings pill + Change | week toggle with dates | +N flu visits, about N x normal | Details ]
    Row A2: only while no settings are saved: [ What kind of hospital is this? 4 hospital-type option cards ]
    Row B:  [ Beds ] [ Staff ]                        each card face: one big number, at most one smaller line,
            [ Medicines and tests ] [ Vaccines ]      one chip; ONE "Details" toggle with the ranges, totals,
                                                      "how we got this" and that card's own number boxes
    Row C:  [ Your prep checklist ] [ Weekly brief ]
The settings live in ONE place: the hero pill's "Change" pop-up (hospital type, or all numbers in a dialog).

All numbers come from src/prepare.py (the hospital's own settings x the forecast). Planning estimates,
shown as ranges and as "extra vs a normal week", never as orders.
"""
import json
import math

import streamlit as st

import zlib

import components as K
import data_in as DI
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
K.step_bar(4, ws, f)


# ---------------------------------------------------------------- "Your numbers": a 4-step question form
#
# The questions ask in counts (src/prepare.py QUESTIONS); settings.json keeps rates. Answers live in
# st.session_state[A_KEY] so they survive moving between steps (Streamlit forgets widgets that aren't drawn).
# Flags: demo = a demo hospital's own settings; example = a hospital-type preset (and which), not edited since.
# Any edit clears them, so a pill is shown only while the numbers really are someone else's.

STEP_LABELS = {"Beds": "1 Beds", "Staff": "2 Staff", "Medicines and tests": "3 Medicines", "Vaccines": "4 Vaccines"}
STEP_RESOURCE = {"Beds": "beds", "Staff": "staff", "Medicines and tests": "medicines", "Vaccines": "vaccines"}
CARD_QUESTIONS = {   # the "Edit" pop-up on each card: its own questions, then the ones under "More"
    "beds": (["admit_pct", "stay_days", "beds_available"], []),
    "staff": (["patients_per_nurse", "minutes_per_visit"], ["shifts_per_day"]),
    "medicines": (["tested_pct", "antiviral_pct"], []),
    "vaccines": (["staff_total", "staff_vaccinated"], ["offered_pct", "accept_pct", "doses_in_stock"]),
}
Q_BY_KEY = {q.key: q for q in PR.QUESTIONS}
OPTIONAL_Q = {k for keys in PR.OPTIONAL.values() for k in keys}
NO_FLAGS = {"demo": False, "example": False, "preset": None}


def q_label(q):
    return q.text + (" (optional)" if q.key in OPTIONAL_Q else "")


def flags_of(settings):
    return {"demo": settings.demo, "example": settings.example, "preset": settings.preset}


def _keys():
    slug = ws.slug
    return f"answers::{slug}", f"answer_flags::{slug}", f"answers_src::{slug}"


def init_answers(settings):
    """Load the saved settings into the form once, and again whenever the saved file changes."""
    a_key, f_key, src_key = _keys()
    src = json.dumps([settings.values, flags_of(settings)], sort_keys=True)
    if st.session_state.get(src_key) != src:
        st.session_state[a_key] = PR.to_answers(settings.values)
        st.session_state[f_key] = flags_of(settings)
        st.session_state[src_key] = src


def _edited(wkey, qkey):
    a_key, f_key, _ = _keys()
    st.session_state[a_key][qkey] = st.session_state[wkey]
    st.session_state[f_key] = dict(NO_FLAGS)                          # your own number now


def _apply_preset(key):
    """One click: save the hospital type's example starting values (replaces the current numbers)."""
    PR.apply_preset(ws, key)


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
    step_key = f"{prefix}_step::{ws.slug}"
    st.session_state.setdefault(step_key, PR.GROUPS[0])
    st.segmented_control("Step", PR.GROUPS, key=step_key, format_func=STEP_LABELS.get, required=True,
                         label_visibility="collapsed")
    step = st.session_state[step_key]
    i = PR.GROUPS.index(step)
    st.html(f"<div class='fw-label' style='margin-top:4px'>Step {i + 1} of {len(PR.GROUPS)} · {step}</div>")

    for q in PR.QUESTIONS_BY_GROUP[step]:
        wkey = f"{prefix}::{ws.slug}::{q.key}"
        v = answers.get(q.key)
        st.session_state[wkey] = None if v is None else min(max(float(v), q.lo), q.hi)
        st.number_input(q_label(q), min_value=float(q.lo), max_value=float(q.hi), value=None, step=float(q.step),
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
               or flags != flags_of(saved))
    row = st.container(horizontal=True, vertical_alignment="center", key=f"{prefix}_steps_nav")
    with row:
        st.button("← Back", key=f"{prefix}_back", on_click=_go, args=(step_key, -1), disabled=i == 0)
        st.button("Next →", key=f"{prefix}_next", on_click=_go, args=(step_key, 1), disabled=i == len(PR.GROUPS) - 1)
        clicked = st.button("Save", type="primary", key=f"{prefix}_save")
        has_own = set(saved.values) - {"shifts_per_day"}                 # 3 shifts is pre-filled, not "saved"
        st.html(f"<span class='fw-small'>{'Not saved yet' if unsaved else 'Saved' if has_own else ''}</span>")
    if clicked:
        if errors:
            for e in errors.values():
                st.error(e)
        else:
            PR.save_settings(ws, values, demo=flags["demo"], example=flags["example"], preset=flags["preset"])
            st.rerun()


def edit_card(rkey, settings):
    """A card's own number boxes (inside its Details toggle). Saving changes only those settings
    (so only this card moves, plus Staff's nurse hours when the Beds numbers change: they come from beds in use)."""
    main, more = CARD_QUESTIONS[rkey]
    answers = PR.to_answers(settings.values)
    ver = zlib.crc32(json.dumps(settings.values, sort_keys=True).encode())   # fresh boxes after every save

    def box(k):
        q = Q_BY_KEY[k]
        v = answers.get(k)
        wkey = f"ed::{ws.slug}::{k}::{ver}"
        if wkey not in st.session_state:          # created empty, filled from the saved numbers: clearing works
            st.session_state[wkey] = None if v is None else min(max(float(v), q.lo), q.hi)
        val = st.number_input(q_label(q), min_value=float(q.lo), max_value=float(q.hi), value=None,
                              step=float(q.step), format="%g" if q.step < 1 else "%.0f", placeholder="not set",
                              key=wkey)
        st.html(f"<div class='fw-small fw-hint'>{K.esc(q.hint)}</div>")
        return val

    with st.container(key=f"edit_{rkey}"):
            with st.form(f"form_edit_{rkey}", border=False):
                st.html("<div class='fw-label' style='margin-top:10px'>Your numbers for this card</div>"
                        "<div class='fw-small'>Leave a box empty if you don't know it yet.</div>")
                typed = {k: box(k) for k in main}
                if more:
                    with st.expander("More"):
                        typed.update({k: box(k) for k in more})
                saved = st.form_submit_button("Save", type="primary")
            if saved:
                new = {**answers}
                for k, v in typed.items():
                    if v is None:
                        new.pop(k, None)
                    else:
                        new[k] = v
                values, errors = PR.from_answers(new)
                clean, errs = PR.validate(values)
                own = {"staff_vaccinated_pct" if k == "staff_vaccinated" else k for k in typed}
                errors = {k: e for k, e in {**errors, **errs}.items()
                          if k in own or k in typed}
                if errors:
                    for e in errors.values():
                        st.error(e)
                    return
                merged = {k: v for k, v in settings.values.items() if k not in own}
                merged.update({k: v for k, v in clean.items() if k in own})
                merged.setdefault("shifts_per_day", PR.SHIFTS_PER_DAY_DEFAULT)
                same = (set(merged) == set(settings.values)
                        and all(math.isclose(merged[k], settings.values[k]) for k in merged))
                if not same:
                    PR.save_settings(ws, merged)                    # your own numbers: the pill goes away
                st.rerun()


def preset_options():
    """The four hospital-type option cards (shown while no settings are saved)."""
    with st.container(key="wcard_presets"):
        st.html("<div class='fw-title'>What kind of hospital is this?</div>"
                "<div class='fw-small'>One click fills example starting values for every number on this page, so "
                "you see results straight away. They are examples, not official norms. Adjust them anytime.</div>")
        cols = st.columns(4)
        for col, k in zip(cols, PR.PRESET_ORDER):
            with col, st.container(key=f"preset_opt_{k}"):
                st.button(PR.PRESET_LABELS[k], key=f"preset_{k}", on_click=_apply_preset, args=(k,),
                          width="stretch")
                st.html(f"<div class='fw-small'>Example: {PR.PRESETS['beds_available'][k]} flu beds · "
                        f"{PR.PRESETS['staff_total'][k]} staff</div>")


@st.dialog("Your numbers", width="large")
def settings_dialog():
    step_form("dlg")


def settings_control(settings):
    """The ONE settings pill (hero) and its 'Change' pop-up: hospital type, or every number in a dialog."""
    with st.container(key="ptags", horizontal=True, vertical_alignment="center", gap="small"):
        st.html(K.pill(K.esc(K.settings_pill(settings)), "#FFFFFF", T.INK,
                       title="Example values are examples, not official norms." if settings.example else ""),
                width="content")
        with st.popover("Change", key="pop_settings"):
            st.html("<div class='fw-label'>Hospital type</div><div class='fw-small'>Replaces all the numbers on this "
                    "page with example starting values for that type (examples, not official norms).</div>")
            for k in PR.PRESET_ORDER:
                st.button(PR.PRESET_LABELS[k], key=f"chg_{k}", on_click=_apply_preset, args=(k,), width="stretch")
            st.html("<div class='fw-label' style='margin-top:8px'>Or your own numbers</div>")
            if st.button("Adjust all numbers", key="adjust_all", type="primary", width="stretch"):
                settings_dialog()


# ---------------------------------------------------------------- no forecast: the same fallback heroes as Forecast
if ws is None:
    DI.no_hospital_card("p_start")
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
        if st.button("Go to Upload", type="primary", key="p_btn_to_data"):
            DI.open_step1(tab=None if blocked else "Add one week")
    K.footer(ws)
    st.stop()

# ---------------------------------------------------------------- the plan
settings = PR.load_settings(ws)
plans = PR.plan_from(f, feat, settings)
init_answers(settings)
week_label = st.session_state.get("prep_week") or "Next week"
plan = plans[1 if week_label == "Next week" else 2]

# Row A: hero (one settings pill, dates in the week toggle, details folded away)
head, mult, line, small = K.prepare_hero_text(plan)
b = T.BANDS[plan.band]
with st.container(key=f"phero_{plan.band}"):
    settings_control(settings)
    st.segmented_control("Week", ["Next week", "Week after"], key="prep_week", default="Next week",
                         label_visibility="collapsed", required=True,
                         format_func=lambda o: f"{o} · {K.week_range(plans[1 if o == 'Next week' else 2].week_start)}")
    st.html(f"<div class='fw-display' style='font-weight:800;font-size:clamp(44px,6vw,72px);line-height:0.95;"
            f"letter-spacing:-0.04em;color:{T.INK if plan.band != 'Normal' else b['text']}'>{head}</div>"
            + (f"<div class='fw-display' style='font-weight:700;font-size:22px;letter-spacing:-0.02em;margin-top:8px;"
               f"color:{T.INK}'>{mult}</div>" if mult else ""))
    with st.expander("Details"):
        st.html(f"<div style='font-size:16px;font-weight:500'>{line}</div>"
                f"<div class='fw-small' style='font-size:14px;margin-top:4px'>{small}</div>")

# Row A2: only while no settings are saved -> the hospital-type options
if not settings.demo and not (set(settings.values) - {"shifts_per_day"}):
    preset_options()

# Row B: the four resource cards (2 x 2): the face, then one Details toggle
order = ["beds", "staff", "medicines", "vaccines"]
for row in (order[:2], order[2:]):
    cols = st.columns(2)
    for col, key in zip(cols, row):
        res = plan.resources[key]
        with col, st.container(key=f"wcard_res_{key}"):
            st.html(K.card_head(res))
            if res.ready:
                st.html(K.card_face(res))
            else:
                st.html("<div class='fw-display' style='font-weight:700;font-size:22px;letter-spacing:-0.02em;"
                        "margin-top:14px'>Add your numbers to see this</div>"
                        "<div class='fw-small'>Needs: "
                        + ", ".join(PR.BY_KEY[k].label[0].lower() + PR.BY_KEY[k].label[1:] for k in res.missing)
                        + ".</div>")
            with st.expander("Details" if res.ready else "Add your numbers"):
                if res.ready:
                    st.html(K.card_details(res))
                edit_card(key, settings)

# Row C: checklist (short items; their numbers are on the cards and in the brief) + weekly brief
c1, c2 = st.columns(2)
internal = K.DISPLAY_TO_INTERNAL
h1, h2 = f.horizons
tier = G.readiness_tier(internal[h1.band], internal[h2.band], h2.probabilities["High"])
items = G.PREP_SHORT[tier]
numbers = [K.checklist_number(G.PREP_RESOURCE.get(t), plans[1]) for t in items]
with c1, st.container(key="wcard_prep"):
    keys = [f"prep::{ws.slug}::{tier}::{i}" for i in range(len(items))]
    done = sum(bool(st.session_state.get(k)) for k in keys)
    st.html(f"<div style='display:flex;justify-content:space-between;align-items:baseline'>"
            f"<span class='fw-title'>Your prep checklist</span>"
            f"<span class='fw-small'>{done} of {len(items)} done</span></div>"
            f"<div class='fw-small'>{G.HEALTH_TEAM[tier]['title']}</div>")
    for k, text in zip(keys, items):
        st.checkbox(text, key=k)
with c2, st.container(key="wcard_brief"):
    st.html("<div class='fw-title'>Weekly brief</div><div class='fw-small'>One page to share or print.</div>")
    brief = K.weekly_brief(ws, f, plans, G.HEALTH_TEAM[tier]["title"], list(zip(items, numbers)), data_to)
    st.download_button("Download weekly brief", brief.encode("utf-8"),
                       f"epitrend_brief_{ws.slug}_{data_to}.html", "text/html", type="primary", key="dl_brief")

K.footer(ws)
