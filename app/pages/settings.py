"""Settings: service area, alert sensitivity, recipient groups, workspace name (session only)."""
import streamlit as st

import data as D
import guidance as G
import state as S

pred = D.load_predictions()
states = sorted(pred["state"].dropna().unique())

st.html("<div class='fw-note' style='margin:0 0 12px 0'>Demo: settings reset when the app restarts.</div>")

left, right = st.columns(2, gap="medium")
with left:
    with st.container(key="card_area"):
        st.html("<div class='fw-section'>Service area</div><div class='fw-muted'>The states your facility covers. "
                "The Overview shows the first one; Alerts start with all of them.</div>")
        st.multiselect("Service area states", states, label_visibility="collapsed", **S.bind("service_area"))

    with st.container(key="card_ws"):
        st.html("<div class='fw-section'>Workspace name</div>")
        st.text_input("Workspace name", label_visibility="collapsed", max_chars=60, **S.bind("workspace"))

with right:
    with st.container(key="card_sens"):
        st.html("<div class='fw-section'>Alert sensitivity</div><div class='fw-muted'>A Medium forecast becomes "
                "\"Medium, watch closely\" when the chance of High in 2 weeks reaches this level. Lower means "
                "earlier warnings but more false alarms; higher means fewer alarms but less warning.</div>")
        st.slider("Watch-closely threshold (%)", 20, 50, step=1, format="%d%%", **S.bind("threshold_pct"))
        watched = sum(G.readiness_tier(r.pred_h1, r.pred_h2, r.p_high_h2, watch=S.threshold()) == G.WATCH
                      for r in pred.itertuples())
        st.html(f"<div class='fw-muted'>At {st.session_state.threshold_pct}%, {watched} state"
                f"{'s are' if watched != 1 else ' is'} \"Medium, watch closely\" this week "
                f"(default {int(G.WATCH_P_HIGH_H2 * 100)}%).</div>")

    with st.container(key="card_groups"):
        st.html("<div class='fw-section'>Recipient groups</div><div class='fw-muted'>One group per line. "
                "These appear as recipients on the Alerts page.</div>")
        if "_w_groups_text" not in st.session_state:
            st.session_state["_w_groups_text"] = "\n".join(st.session_state.groups)

        def _save_groups():
            lines = [g.strip() for g in st.session_state["_w_groups_text"].splitlines() if g.strip()]
            st.session_state.groups = list(dict.fromkeys(lines)) or list(G.GROUPS)

        st.text_area("Recipient groups", key="_w_groups_text", on_change=_save_groups, height=160,
                     label_visibility="collapsed")
        st.html("<div class='fw-muted'>Groups without their own wording use the public wording.</div>")
