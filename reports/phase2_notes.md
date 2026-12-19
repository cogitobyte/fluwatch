# Phase 2 notes: hospital engine

_Written 2026-12-20. The numbers come from `python run.py hospital --demo general|urgent` and from
`reports/phase1_results.md` (D2)._

## What the demo hospitals say

Both demos are built from real public surveillance data scaled to hospital size (not real hospitals). Each one
is pinned to the country-level snapshot it was built with, which ends in the week starting 2026-10-25.

**Demo General Hospital** (~1,000 visits/week, 2022-23 to 2026-10-25)
- **Confidence: High**, because it has its own lines (epidemic line 2.85%, High line 4.82%). Data check: all
  checks passed.
- In the latest week, the flu-like share was 3.33%, which is **Elevated**. It fell this week and is 69% of the way
  to the High line, while the country-level flu signal is rising.
- **Forecast:** next week Elevated (89%; expected 29–49 flu-like visits, probability-weighted about 40). In 2
  weeks Elevated (56%), with a **42% chance of High**.
- **Backtest** (a model that never saw the source data, trained only on seasons before 2023-24):
  - next-week forecast right in 137 of 160 past weeks (86%)
  - warned 1 week early on 6 of 12 rises into Elevated or High, with 7 false alarms
  - 2 weeks ahead: 120 of 159 right, 7 of 12 rises caught, 15 false alarms

**Demo Urgent Care** (~600 visits/week, flu-like share ×1.4, 2025-26 and the current season only)
- **Confidence: Reduced**, because it uses provisional lines (epidemic line 4.07%, High line 8.23% = 4.07 × 2.024).
  The UI shows: "You have 1 season of data, so these lines are estimated. They'll firm up after 3 seasons."
- In the latest week, the flu-like share was 4.26%, which is **Elevated**.
- **Forecast:** next week Elevated (93%; 24–48 flu-like visits). In 2 weeks Elevated (89%).
- **Backtest:** only **3 past weeks** can be scored. The season before the current one has no earlier season, so
  it has no lines. The headline says this is too few weeks to mean much.
- **Data check:** one warning, a one-week drop in the week of 2026-09-20. The blip is in the **source data**,
  not a simulation artefact. In that CDC week the source's total patients jumped about 5× (67,717 against
  roughly 13,000 in a normal week) while flu-like visits stayed normal, so the flu-like share fell to 0.58% for
  one week. This looks like a reporting error in the public data, and the check catches it.

## Known limits

- **Simulated hospitals.** All hospital evidence (Phase 1 C, D, D2 and the demos) comes from real regional
  counts thinned to hospital size. Real hospitals can differ in ways thinning doesn't capture: case mix, coding
  habits, reporting gaps and holiday effects.
- **Country-level signal and quiet weeks are US data.** The model's national context and the quiet-week flags
  that every hospital's lines rely on come from CDC ILINet and the clinical labs. A real Indian deployment needs
  Indian country-level data, for example WHO FluNet (India, weekly) and IDSP ILI-type reporting. The model
  probably also needs retraining or at least re-validation with that signal.
- **Legacy API endpoints: already retired.** On 2026-12-20 Delphi's legacy `fluview` and `fluview_clinical`
  endpoints answered "no longer provides data with time values after 2026-09-22". The V5 host
  (`delphi.cmu.edu`) could not be reached from this machine (connection timeout), and its documentation lists
  no week-range filter, so **no V5 client was written**. Consequences:
  - country-level data currently ends at the bundled 2026 week 43
  - a real upload with more recent weeks is told "Country-level data ends 31 Oct 2026. Add newer CDC files to
    refresh." and gets one step lower confidence
  - the demos are unaffected (pinned snapshots)
  - **decision (2026-12-20): keep the manual refresh.** Add fresh CDC FluView files to `data/raw/` and run
    `python run.py refresh-national`. The exact steps are in the README section "Refreshing the country-level
    data". The two alternatives are listed under *Future work* below.
- **Partial first seasons.** `compute_lines` counts any season with data as a season. If a hospital's first
  season is partial (for example, it starts in March), that season's maximum still counts as a "peak" for the
  full rule. That could lower the High line. A minimum-weeks-per-season rule would fix this; it isn't added
  yet.
- **Real-upload backtest is mildly optimistic.** It uses the deployed model, which never saw the hospital but
  was trained on other locations during the same seasons.
- **Stale-data rule.** Confidence is lowered only when the country-level data is **2 or more** weeks behind the
  hospital's latest week. One week behind is CDC's normal publication delay. This threshold is a design choice.

## Things that surprised me

1. **Delphi's national values use different definitions from ours.** Its national %ILI pools all visits
   (2.26% in 2023 week 40), while ours, like the training data, averages the locations (1.99%). Its national lab
   row also counts specimens that aren't assigned to any location. Fetching **per-location** rows for both
   reproduces our training values **exactly**: same test counts, same percentages. So that's what
   `src/national.py` does.
2. **Provisional lines win on average, but not at a matching level.** At ×1.0, provisional lines score 0.036
   macro-F1 *below* state lines (1 season, 1 week ahead). The +0.042 average comes from mismatched levels, where
   state lines either miss most High weeks (×0.7) or raise about 1,000 false High alarms (×1.5). The report says
   this explicitly. The product doesn't use state lines anyway, because of the no-region rule.
3. **The spike rule had to mean "one week, then straight back".** Taken literally ("a change more than 3× the
   typical weekly change"), it would flag almost every week of a normal epidemic rise. I implemented it as a
   blip that jumps and comes straight back, plus a separate "possible" flag for a large jump in the latest week,
   where there's no next week to check yet.
4. **Streamlit's test harness opens pages in a way that skips the navigation result.** The legacy pages crashed
   in the headless test (but would not in a browser) until their session setup ran on every page. It does now,
   and nothing extra is shown on screen.

## Future work

- **V5 client for the public US source.** Replace the legacy fetch in `src/national.py` with Delphi's V5 API
  (sources `fluview_ilinet` and `fluview_resp_lab_clinical`, host `delphi.cmu.edu`, anonymous access
  rate-limited). It must keep our definitions by fetching per-location rows: averaged %ILI, and lab positivity
  summed over locations. The V5 host was unreachable from the development machine, and its documentation shows
  no week-range filter, so this needs testing from a network that can reach it. Only `src/national.py` and the
  URLs in `config.py` would change.
- **Indian country-level signal.** For a deployment in India, replace the US country-level signal with Indian
  data: **WHO FluNet** (India, weekly lab results: tests and influenza positives, for the positivity and quiet
  weeks) and ILI-type syndromic reporting from **IDSP** (for the country-level ILI level). This changes what
  the model's 4 country-level features mean, so the model needs re-validation, and probably retraining, with
  the new signal before its forecasts can be trusted.

## Decisions taken in this phase (agreed beforehand)

- Confidence ladder High → Reduced → Low → no forecast. "Low" means a forecast is still shown, with a strong
  warning.
- The Hospital forecast page is the app's home, with a neutral header and footer. The old pages sit in a
  "Legacy (US states)" navigation group.
- Real uploads are backtested with the deployed model, with the caveat above.
- D2 stop rule: provisional lines more than 0.02 macro-F1 below the state-line reference on average over the 6
  cells. Not triggered (+0.042 with 1 season, +0.062 with 2 seasons).
- Constant `hospital_id`, `site_id` and `facility_id` columns are allowed. Personal-data words are rejected.
- Dates are read as ISO (YYYY-MM-DD) first, then day-first (DD/MM/YYYY, as used in India).
