"""Alerts: what do we tell staff, partners and the public?

Drafts are generated from the readiness tier and wording in guidance.py, edited by a person,
and approved into a log. Nothing is ever sent.
"""
import hashlib
from datetime import datetime

import pandas as pd
import streamlit as st

import data as D
import guidance as G
import state as S
import style as UI

NOTICE = "Prototype: alerts are drafted for human review and are never sent automatically."


def desk():
    """The alert desk (Facility view)."""
    pred = D.load_predictions()
    states = sorted(pred["state"].dropna().unique())
    by_state = pred.set_index("state")

    st.html(f"<div class='fw-note' style='margin:0 0 12px 0'><b>{NOTICE}</b></div>")

    # default states: "Draft an alert" from Overview, else the service area
    prefill = st.session_state.pop("alert_prefill", None)
    if prefill:                                    # arrived via "Draft an alert" on the Overview
        st.session_state["_al_states"] = [s for s in prefill if s in states]
    elif "_al_states" not in st.session_state:     # otherwise start from the Settings service area
        st.session_state["_al_states"] = [s for s in st.session_state.service_area if s in states]
    if "_al_groups" not in st.session_state:
        st.session_state["_al_groups"] = [g for g in ["Hospitals", "Public"] if g in st.session_state.groups]


    def tier_of(state):
        r = by_state.loc[state]
        return G.readiness_tier(r["pred_h1"], r["pred_h2"], r["p_high_h2"], watch=S.threshold())


    def build_message(sel_states, groups):
        """One block per state, one line per recipient group. Wording comes from guidance.py."""
        blocks = []
        for s in sel_states:
            t = tier_of(s)
            if t is None:
                blocks.append(f"{s}: no forecast available this week.")
                continue
            lines = [f"{s}: {G.TIER_NAMES[t]} (data through {D.fdate(by_state.loc[s, 'date'])})"]
            for g in groups:
                wording = G.ALERT_WORDING.get(g, G.ALERT_WORDING["Public"])[t]
                lines.append(f"  To {g}: {wording}")
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)


    # ---------------------------------------------------------------------------
    # 1-3. Compose
    # ---------------------------------------------------------------------------
    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        with st.container(key="card_compose"):
            st.html("<div class='fw-section'>New alert</div>")
            groups = st.multiselect("Recipients", st.session_state.groups, key="_al_groups")
            sel = st.multiselect("States", states, key="_al_states")
            if not sel or not groups:
                st.html("<div class='fw-muted'>Choose at least one recipient group and one state to draft a message.</div>")
                message = ""
            else:
                draft = build_message(sel, groups)
                # a new text box (with a fresh draft) whenever the states or groups change
                box_key = "_al_msg_" + hashlib.md5(draft.encode()).hexdigest()[:10]
                message = st.text_area("Message draft (edit before approving)", draft, height=260, key=box_key)
                st.html("<div class='fw-muted'>Planning prompts only. No quantities are given because FluWatch has "
                        "no hospital, staffing or stock data.</div>")

    # ---------------------------------------------------------------------------
    # 4. Preview + 5. approve
    # ---------------------------------------------------------------------------
    with right:
        with st.container(key="card_preview"):
            st.html("<div class='fw-label'>Preview: what recipients would see</div>")
            if message:
                chips = " ".join(UI.chip(G.TIER_BAND[t], f"{s}: {G.TIER_NAMES[t]}")
                                 for s in sel if (t := tier_of(s)) is not None)
                body = message.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
                st.html(f"<div class='fw-notice'><div class='kicker'>Flu activity alert · "
                        f"{st.session_state.workspace} · {D.fdate(pd.Timestamp.today())}</div>"
                        f"<div style='margin:8px 0'>{chips}</div>"
                        f"<div style='font-size:14px;line-height:1.6'>{body}</div>"
                        f"<div class='fw-muted' style='margin-top:8px'>To: {', '.join(groups)}</div></div>")
            else:
                st.html("<div class='fw-muted'>The preview appears once a draft exists.</div>")

            b1, b2 = st.columns(2)
            entry = None
            if b1.button("Approve draft", type="primary", disabled=not message, width="stretch"):
                entry = "Approved"
            if b2.button("Save as draft", disabled=not message, width="stretch"):
                entry = "Draft"
            if entry:
                st.session_state.alert_log.insert(0, {
                    "status": entry, "time": datetime.now().strftime("%d %b %Y %H:%M"),
                    "states": ", ".join(sel), "groups": ", ".join(groups),
                    "tier": ", ".join(G.TIER_NAMES[t] for s in sel if (t := tier_of(s)) is not None),
                    "message": message})
                st.toast(f"{entry}: added to the alerts log. Nothing was sent.")

    # ---------------------------------------------------------------------------
    # 7. Inbox: newest first
    # ---------------------------------------------------------------------------
    log = st.session_state.alert_log
    with st.container(key="card_inbox"):
        st.html(f"<div class='fw-section'>Alerts log</div><div class='fw-muted'>{len(log)} item"
                f"{'s' if len(log) != 1 else ''} this session. {NOTICE}</div>")
        if not log:
            st.html("<div class='fw-muted' style='margin-top:10px'>No alerts drafted yet.</div>")
        for i, a in enumerate(log):
            c1, c2 = st.columns([6, 1], vertical_alignment="center")
            status_style = (("#E6F4EA", "#1E5E34") if a["status"] == "Approved" else ("#EEF2F7", UI.NAVY))
            c1.html(f"<div class='fw-row'><span class='fw-chip' style='background:{status_style[0]};"
                    f"color:{status_style[1]}'>{a['status']}</span><span class='name'><b>{a['states']}</b> · "
                    f"{a['groups']}<br><span class='fw-muted'>{a['tier']}</span></span>"
                    f"<span class='fw-muted'>{a['time']}</span></div>")
            if a["status"] == "Draft" and c2.button("Approve", key=f"_al_ok_{i}_{a['time']}"):
                a["status"] = "Approved"
                st.rerun()
        if log:
            with st.expander("Log as a table"):
                table = pd.DataFrame(log)[["time", "status", "states", "groups", "tier"]]
                st.dataframe(table, hide_index=True, width="stretch")
            st.download_button("Download log (CSV)", pd.DataFrame(log).to_csv(index=False).encode("utf-8"),
                               file_name="fluwatch_alerts_log.csv", mime="text/csv")


if st.session_state.view == "Public":
    with st.container(key="card_public"):
        st.html("<div class='fw-section'>Alerts are for facility teams</div>"
                "<div class='fw-muted'>Switch the view to Facility in the header to draft alerts. "
                "The public notice for your area is on the Overview page.</div>")
else:
    desk()
