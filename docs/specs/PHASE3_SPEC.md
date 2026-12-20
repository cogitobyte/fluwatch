# Phase 3 spec: the Prepare page (staff, beds, vaccines, medicines)

Put this file in the project root, then tell Claude Code:
"Read PHASE3_SPEC.md, UI_SPEC_V4.md and the current app/ and src/, then show me your plan before writing code."

---

## Goal

The Forecast page says **will flu rise and how many flu-like visits** (e.g. 29–49 next week). The **Prepare** page turns that into **what the hospital should get ready** for the next 1–2 weeks:
- **staff**
- **beds**
- **vaccines**
- **medicines and tests**

These are **planning estimates from the hospital's own settings**, shown as ranges, never as orders.

**Rules:**
- **No invented defaults.** Every conversion number comes from the hospital's Settings. Demo hospitals get clearly labelled demo settings (section 2).
- **Always ranges** (low / likely / high), and always **"extra vs a normal week"** as the main number, with the total in small text.
- Engine logic goes in `src/prepare.py`, with tests. UI in `app/`, in the same pastel bento style as UI v4. No US state names (extend the existing test to the new strings).

## 1. Inputs from the forecast (already exist)

For each horizon h1 and h2, from `forecast_hospital`:
- expected flu-like visits: low, likely (the probability-weighted value) and high
- expected total visits (mean of the last 4 weeks)
- band, probabilities and tier (from `guidance.py`)

**Normal week baseline:** the median weekly flu-like visits over the hospital's **Normal-band weeks** in the last 52 weeks (with the hospital's own or provisional lines). If there are fewer than 8 such weeks, use the median of all weeks below the epidemic line in its history, and note it. Store this as `baseline_visits`.

## 2. Hospital settings (Settings card on the Prepare page, saved in the workspace)

Saved to `data/hospitals/<slug>/settings.json`. Each has a short label, a one-line "how to find this" hint, and sensible validation ranges.

| Group | Setting | Unit | Used for |
|---|---|---|---|
| Beds | % of flu-like visits admitted | % | admissions |
| Beds | Average stay of a flu admission | days | beds occupied |
| Beds | Flu beds normally available | beds | "fits / short by N" |
| Staff | Patients per nurse per shift (wards) | patients | nurse shifts per day |
| Staff | Minutes of clinician time per flu-like visit (OPD/ER) | minutes | clinician hours per week |
| Medicines and tests | % of flu-like visits tested for flu | % | test kits |
| Medicines and tests | % of flu-like visits given antivirals | % | antiviral courses |
| Vaccines | Total staff | people | staff doses |
| Vaccines | Staff already vaccinated this season | % | staff doses still needed |
| Vaccines | % of all visitors offered a flu shot | % | patient doses |
| Vaccines | % of those who accept | % | patient doses |
| Vaccines | Vaccine doses in stock | doses | "enough / short by N" |

- **Missing settings:** that resource card shows "Add your numbers to see this" with a button that opens Settings. The other cards still work.
- **Demo settings:** for the two demo hospitals, pre-fill **example** values, marked in `settings.json` as `"demo": true`, with a visible pill on the page, "Demo settings: replace with yours". Keep them plausible and round (e.g. 8% admitted, 4 days, 5 patients per nurse, 15 min per visit, 60% tested, 30% antivirals, 400 staff, 55% vaccinated, 10% offered, 40% accept, 150 doses). **Never show these to a non-demo workspace.**

## 3. Calculations (`src/prepare.py`)

For each horizon, and for each of low / likely / high visits **V** (and the baseline **V₀** for the "extra" numbers):

- **Admissions per week** A = V × admit%
- **Beds occupied (average over the week)** B = A × stay_days / 7
- **Nurse shifts per day** N = ceil(B / patients_per_nurse) × shifts_per_day. Use 3 shifts a day as a labelled constant in settings, editable.
- **Clinician hours per week** C = V × minutes_per_visit / 60
- **Flu test kits per week** T = V × tested%
- **Antiviral courses per week** R = V × antiviral%
- **Extra vs normal** for each of the above = value(V) − value(V₀). Never show a negative extra as a "need": show "about normal" when ≤ 0.
- **Bed fit:** compare B(high) with beds available → "Fits" / "Tight" (B(high) > 85% of available) / "Short by N".
- **Vaccines** (doesn't scale with the forecast):
  - staff doses still needed = staff × (1 − vaccinated%)
  - patient doses per week = total visits × offered% × accept%
  - weeks of stock = stock / (patient doses per week + staff doses still needed / 2)

  **Urgency** comes from the forecast: Elevated or High (or rising) → "Push vaccination now". Normal → "Keep offering".
- Round to whole numbers (beds, shifts, kits, courses, doses) and to 0.5 h for clinician hours. Return a dataclass with the low, likely and high values, the extra, the total and the inputs used, so the UI can show "how we got this".

**Tests (`tests/test_prepare.py`):**
- each formula on a hand-worked example
- "extra" clamps at "about normal"
- the bed-fit thresholds
- missing settings give a clear "not set" state (never a crash or a zero)
- vaccine numbers don't change when only the forecast band changes, but the urgency does
- demo settings never load for a non-demo workspace

## 4. The Prepare page (UI, pastel bento)

Add the **Prepare** pill to the nav: Forecast · **Prepare** · Your data · How it works.

**Row A: hero (bold, band colour, as on Forecast):**
- pill: "Next week · 1–7 Nov" with a toggle to switch to "Week after"
- big headline: **"+11 flu visits"** (extra vs a normal week, likely value)
- line: "Expect a busier week than normal. Here's what to ready." (Normal band: "About a normal week. Keep routine stock.")
- small: "29–49 flu-like visits expected · normal is about 28"
- the "Demo settings" pill when applicable

**Row B: four resource cards** (2×2 on desktop, stacked on phones). Each one:
- title + small icon (inline SVG, no emoji)
- **big "+N" extra** (likely)
- a **range bar** from low to high, with the likely value marked
- the total in small text ("about 3 beds in use")
- one status chip

| Card | Big number | Status chip |
|---|---|---|
| **Beds** | +N beds | Fits / Tight / Short by N |
| **Staff** | +N nurse shifts a day · +N clinician hours | "Check rosters" if extra > 0 |
| **Medicines and tests** | +N test kits · +N antiviral courses | "Check stock" if extra > 0 |
| **Vaccines** | N staff doses to go · N patient doses a week | "Push now" (amber) / "Keep offering" (mint); "Stock for N weeks" |

Each card has a small "How we got this" toggle showing the formula with the hospital's numbers, e.g. "40 visits × 8% admitted × 4 days ÷ 7 = about 2 beds".

**Row C:**
- **Your prep checklist:** the existing tier checklist (same session state as Forecast), now with numbers attached where relevant, e.g. "Check flu test kits: about +14 vs a normal week".
- **Settings card:** "Your numbers" with the settings form (grouped Beds / Staff / Medicines and tests / Vaccines), a Save button, and the demo pill if applicable.

**Row D: Weekly brief:**
- a **"Download weekly brief"** button: one-page HTML (prints to PDF) with the logo, hospital name, data date, the outlook (both weeks), the four resource numbers with ranges, the checklist and the footer
- footer text: "Planning estimates from your own settings. Not orders, not a diagnosis."

**Forecast page link:** in the "Your prep this week" card on Forecast, add a "See what to prepare →" link to Prepare.

**States:**
- not enough history or blocked data → the Prepare page shows the same fallback hero as Forecast, with no resource cards
- settings missing → cards show "Add your numbers" (see section 2)

## 5. Done when

- All tests pass (old and new), including no place names on the new strings.
- Screenshots at 1440px and 390px saved to `docs/screens/` (via `python run.py screenshots`, extended) for:
  - Prepare with Demo General
  - Prepare with Demo Urgent Care
  - a non-demo workspace with no settings (the "Add your numbers" cards)
  - the downloaded weekly brief, opened and screenshotted
- I can check the "How we got this" math by hand for Demo General.
- README: a "Prepare page" section with the settings table and the formulas.
- `reports/phase3_notes.md`: what the demo shows, the assumptions, and the limits:
  - the estimates depend on the hospital's own ratios
  - flu-like visits aren't confirmed flu
  - vaccine needs don't scale with the forecast
- Commit as "Phase 3: Prepare page".
