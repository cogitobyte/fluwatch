"""About: data, method, limits and sources, in plain words."""
import streamlit as st

import charts as C
import data as D
import guidance as G
import style as UI

history = D.load_history()
results = D.load_results()
card = D.load_model_card()


def section(key, icon, title, body_html):
    with st.container(key=f"card_{key}"):
        st.markdown(f"#### {icon} {title}")
        st.html(f"<div style='font-size:15px;line-height:1.6'>{body_html}</div>")


left, right = st.columns(2, gap="medium")

with left:
    # Data
    n_areas = history["state"].nunique() if history is not None else "n/a"
    seasons = sorted(history["season"].dropna().unique()) if history is not None else []
    excluded = card.get("excluded_seasons", ["2020-21"])
    section("data", ":material/database:", "Data",
            f"Weekly %ILI by state from CDC ILINet (the share of doctor visits for flu-like illness), plus "
            f"national flu lab positivity. Seasons {seasons[0] if seasons else '?'} to {seasons[-1] if seasons else '?'}. "
            f"Season 2020-21 is left out of training because COVID disrupted reporting.")
    k1, k2, k3 = st.columns(3)
    k1.html(UI.kpi("Areas", str(n_areas)))
    k2.html(UI.kpi("Seasons", str(len(seasons))))
    k3.html(UI.kpi("Update", "Weekly"))

    # Model
    feats = [f for f in card.get("features", []) if f != "state"]
    test_seasons = card.get("final_test", {}).get("seasons", ["2023-24", "2024-25", "2025-26"])
    section("model", ":material/model_training:", "Model",
            f"Gradient boosting on {len(feats) or 20} time-based features (recent %ILI, trends, time of year and "
            f"the national picture), plus the state. Trained on older seasons and tested on "
            f"{test_seasons[0]} to {test_seasons[-1]}, which it never saw in training. Leakage tests A (features "
            f"use only the past) and B (lines use only past seasons) pass. Full numbers are on Model performance.")

    # Limits
    section("limits", ":material/report:", "Limits",
            "<ul style='margin:0;padding-left:18px'>"
            "<li>Syndromic data: it counts flu-<i>like</i> illness, so COVID and RSV can raise it.</li>"
            "<li>Reporting delays: recent weeks can be revised, and some states report late (shown as stale).</li>"
            "<li>US data only, and no hospital capacity, staffing or stock data.</li>"
            "<li>About 1 to 2 weeks of warning at most.</li></ul>")

with right:
    # Bands, with a real past season as the diagram
    section("bands", ":material/stacked_line_chart:", "Bands",
            "Each state gets two lines per season, computed <b>from earlier seasons only</b>, so a season never "
            "sets its own lines. The <b>epidemic line</b> is the average %ILI in quiet, non-flu weeks of the "
            "previous 3 seasons plus 2 standard deviations. The <b>High line</b> comes from the peaks of the previous "
            "5 seasons (their 40th percentile), and is always at least 1.25 times the epidemic line. "
            "Below the epidemic line is Low, between the lines is Medium, and above the High line is High.")
    state = st.session_state.active_state
    if history is not None:
        sh = history[(history["state"] == state)].dropna(subset=["ili", "epi_thr", "high_thr"])
        done = [s for s in sorted(sh["season"].unique()) if (sh["season"] == s).sum() >= 40]
        if done:
            with st.container(key="card_bandfig"):
                st.html(f"<div class='fw-muted'>{state}, season {done[-1]}: one curve, two lines, three bands.</div>")
                UI.show(C.bands_diagram(sh[sh["season"] == done[-1]]), key="bands")

    section("related", ":material/link:", "Related work",
            "Inspired by alert portals such as preCURE (Pramod et al.); this version adds leakage-safe "
            "evaluation, baselines and human-approved alerts.")

    links = "".join(f"<li>{UI.link(G.SOURCES[k])}</li>" for k in ("data", "prevention", "hcp", "season", "symptoms"))
    section("sources", ":material/menu_book:", "Sources", f"<ul style='margin:0;padding-left:18px'>{links}</ul>")
