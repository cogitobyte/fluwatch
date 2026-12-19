"""Weekly briefing: the one page a manager forwards. Preview on screen, download as PDF or HTML."""
import streamlit as st

import data as D
import guidance as G
import report as R
import state as S

pred = D.load_predictions()
history = D.load_history()
results = D.load_results()
state = st.session_state.active_state
row = pred[pred["state"] == state].iloc[0]
hist = None if history is None else history[history["state"] == state]

b1, b2, now = D.band_or_none(row["pred_h1"]), D.band_or_none(row["pred_h2"]), D.band_or_none(row["band_now"])
tier = G.readiness_tier(row["pred_h1"], row["pred_h2"], row["p_high_h2"], watch=S.threshold())

reliability = "Model reliability figures are not available (final_test_results.csv is missing)."
if results is not None:
    gb = results[(results["horizon"] == 1) & (results["model"] == "Gradient boosting")]
    if not gb.empty:
        g = gb.iloc[0]
        reliability = (f"Caught {int(g['turns_caught'])} of {int(g['turns_total'])} jumps into High one week early "
                       "on 2023–26 data.")

watch = pred.sort_values("p_high_h2", ascending=False).head(5)
brief = {
    "workspace": st.session_state.workspace, "state": state, "date": D.fdate(row["date"]),
    "headline": f"{state} · {now or 'n/a'} · {D.trend_word(row, hist)}",
    "tiles": [("Now", now, f"Data through {D.fdate(row['date'])}"),
              ("Next week", b1, f"{D.pct(D.band_prob_h1(row, b1))} likely"),
              ("In 2 weeks", b2, f"{D.pct(row['p_high_h2'])} chance of High")],
    "b1": b1, "b2": b2,
    "hist": R.recent_history(hist),
    "tier": G.TIER_NAMES.get(tier, "no forecast"),
    "actions": G.HEALTH_TEAM[tier]["actions"] if tier else ["No forecast available this week."],
    "watch": [(r["state"], D.band_or_none(r["pred_h2"]), D.pct(r["p_high_h2"])) for _, r in watch.iterrows()],
    "reliability": reliability,
}
brief["svg"] = R.trend_svg(brief["hist"], b1, b2)

c1, c2, _ = st.columns([1.3, 1.3, 3], vertical_alignment="center")
try:
    pdf = R.build_pdf(brief)
    c1.download_button("Download briefing", pdf, file_name=f"fluwatch_briefing_{state.replace(' ', '_')}.pdf",
                       mime="application/pdf", type="primary", width="stretch")
except Exception as exc:  # noqa: BLE001  (PDF is a bonus; HTML always works)
    c1.html(f"<div class='fw-muted'>PDF unavailable ({type(exc).__name__}); use HTML.</div>")
c2.download_button("Download as HTML", R.build_html(brief, standalone=True).encode("utf-8"),
                   file_name=f"fluwatch_briefing_{state.replace(' ', '_')}.html", mime="text/html", width="stretch")
st.html("<div class='fw-muted' style='margin:4px 0 14px'>Preview of the one-page briefing for your service area. "
        "The HTML version opens in any browser and prints to PDF.</div>")

st.html(R.build_html(brief))
