# Phase 3 notes: the Prepare page

_Written 2026-12-20. Every number below comes from `src/prepare.py` on the pinned demo hospitals. Test P11
(`tests/test_prepare.py`) checks the Demo General numbers, so they can't drift from this page._

## What the demo shows

Both demos use **example (demo) settings**, shown with a "Demo settings: replace with yours" pill. They are
round, plausible numbers, not real hospital figures (see the README table).

### Demo General Hospital, next week (1–7 Nov), worked by hand

Forecast: Elevated, **29 – 40 – 49** flu-like visits (low – likely – high), about 1,008 total visits a week.
Normal week **V₀ = 17**, the median of its 37 Normal-band weeks in the last year.

| Card | Calculation (likely V = 40, normal V₀ = 17) | Shown |
|---|---|---|
| Hero | 40 − 17 = 23; 40 ÷ 17 = 2.35 | **+23 flu visits**, about **2.4×** a normal week |
| Beds | 40 × 8% × 4 ÷ 7 = 1.83 beds vs 17 × 8% × 4 ÷ 7 = 0.78 → +1.05 | **+1 bed** (about 2 in use) |
| Bed fit | busiest case 49 × 8% × 4 ÷ 7 = 2.24 beds vs 6 available (85% = 5.1) | **Fits** |
| Nurse hours | 1.83 × 24 ÷ 5 = 8.78 h/day vs 0.78 × 24 ÷ 5 = 3.73 → +5.05 | **+5 nurse hours a day** (≈ +0.6 shifts: 5.05 ÷ 8 h) |
| Clinician hours | 40 × 15 ÷ 60 = 10 h vs 17 × 15 ÷ 60 = 4.25 → +5.75 | **+6 clinician hours a week** (rounded to 0.5 h, halves up) |
| Test kits | 40 × 60% = 24 vs 10.2 → +13.8 | **+14 test kits** |
| Antivirals | 40 × 30% = 12 vs 5.1 → +6.9 | **+7 antiviral courses** |
| Staff vaccine doses | 400 × (100% − 55%) | **180 staff doses to go** |
| Patient vaccine doses | 1,008 × 10% × 40% = 40.3 | **40 patient doses a week** |
| Vaccine stock | 150 ÷ (40.3 + 180 ÷ 2) = 1.15 | **Stock for about 1 week**; **Push vaccination now** (Elevated) |

Week after (8–14 Nov): likely 45 visits, so **+28 flu visits** (2.6×). The resource numbers rise to match,
for example +6 nurse hours a day and +17 test kits.

### Demo Urgent Care, next week

Elevated, **24 – 35 – 48** visits. It has only one Normal-band week in the last year, so the **fallback**
applies: V₀ = **13.5**, the median of all 42 of its weeks below its current normal line, and the page says so.
- **Hero:** **+22 flu visits** (21.5 rounded half up), 2.6×.
- **Beds:** **about normal** (0.5 beds in use vs 0.2, with 5% admitted and 2-day stays), **Fits**.
- **Staff:** +1.5 nurse hours a day, +4.5 clinician hours a week.
- **Medicines and tests:** +13 test kits, +6 antiviral courses.
- **Vaccines:** 54 staff doses to go, 24 patient doses a week, stock for about 1 week, **Push vaccination now**.

## Assumptions

- **The forecast's visit range is used as given.** Low/high are the most likely band's range of flu-like
  visits; likely is the probability-weighted value. If likely ever falls outside low–high (possible when the
  High chance is large), the range is widened to include it.
- **Total visits** is the engine's median of the last 4 weeks (1,008 for Demo General). It's the same number
  the Forecast page uses (the spec said mean; the two differ by one visit here).
- **Beds use a steady-state average:** admissions a week × days of stay ÷ 7. It ignores day-to-day peaks
  within a week, which is why the bed fit is judged on the busiest case and has a "Tight" warning at 85%.
- **Nurse hours** (not whole shifts) are the main staff number, so a small change still shows up. Whole shifts
  would round 1.8 beds up to a full nurse and hide the difference. The "≈ shifts" figure is just extra hours ÷
  hours per shift.
- **Vaccines over 2 weeks:** the stock estimate assumes staff still unvaccinated are covered over about
  2 weeks (staff doses ÷ 2 per week), on top of the weekly patient doses.
- **Rounding:** numbers are calculated unrounded and rounded only for display, so a total and its extra can
  differ by one from subtracting the rounded figures (e.g. 8.8 − 3.7 shown, +5 used).

## Limits

- **The estimates are only as good as the hospital's own ratios.** Admission rate, length of stay, nurse
  ratios, test and antiviral rates, and vaccine uptake all come from the settings. A wrong setting gives a
  wrong plan. The demo numbers are examples, not evidence.
- **Flu-like visits aren't confirmed flu.** They include other respiratory viruses (COVID-19, RSV), so test
  kit and antiviral numbers assume the same mix as in the hospital's own past rates.
- **Vaccine needs don't scale with the forecast.** Only the urgency does. Vaccination protects weeks later, so
  the page says "push now" while flu is rising rather than estimating doses from the forecast.
- **1–2 weeks ahead only**, like the forecast. It's not a season plan.
- **Small hospitals have tiny numbers.** At around 1,000 visits a week, flu beds are counted in ones and twos,
  so bed and nurse estimates move in small steps. Ranges and "about normal" make that visible instead of
  hiding it.
- **Planning support, not orders.** Nothing here is a purchase order or a staffing decision, and it is not a
  diagnosis.

## Update: an easier settings form (demo day)

- The settings are now asked as plain questions in **counts** ("Out of 100 flu-like patients, how many do you
  admit?", "How many staff are already vaccinated?"), in four steps with a live preview under each step.
- They are stored as **the same rates** as before, so none of the numbers above changed. Tests P12 and P13
  check the conversion (8 of 100 → 8%; 220 of 400 staff → 55%; both demos round-trip exactly) and the
  "Example values" marker.
- **Fill with demo values** puts Demo General's example numbers into a real hospital's form. If they're
  saved unedited, they stay labelled "Example values: replace with yours", so example numbers are never
  passed off as the hospital's own. Any edit removes the label.
- A staff-vaccinated count above total staff is rejected, and nothing is saved.
