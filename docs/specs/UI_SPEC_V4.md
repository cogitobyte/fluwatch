# UI spec v4: FluWatch "pastel bento" redesign (Streamlit)

Put this file in the project root, and the mockup screenshot at `docs/mockup.png`. Then tell Claude Code:
"Read UI_SPEC_V4.md and look at docs/mockup.png. Show me your plan, then redesign the hospital app to match. Don't change the engine (src/), only app/."

---

## 0. Goal and rules

Make the hospital flow look like `docs/mockup.png`:
- a cream page and rounded bento cards
- one bold coloured **hero card** for the forecast
- big numbers, few words
- a chunky display font

It should be stylish and Gen Z, but still trustworthy: playful in the **look**, never in jokes about illness.

**Rules:**
- **Engine untouched.** All numbers come from `src/hospital.py` (forecast, backtest, checks) and `app/guidance.py`. Nothing is hard-coded except labels.
- **No US state names** anywhere in this flow. The existing no-place-names test must still pass, and should be extended to the new UI strings.
- Words: **one short line per idea.** Anything longer goes behind an expander or a "How it works" link.
- Every value from a user (hospital name, uploaded file contents) is passed through `html.escape` before it goes into any HTML string.

## 1. Design tokens (`app/theme.py`)

| Token | Value | Use |
|---|---|---|
| `bg` | `#FBF6EE` | page (cream) |
| `ink` | `#1B1530` | text, dark cards, primary buttons |
| `ink_soft` | `#4A4360` | secondary text |
| `card` | `#FFFFFF` + border `#EEE6DA` | white cards |
| `lilac` | `#E6E0FF` (text on it `#3E3566`) | accent cards |
| `lilac_soft` | `#F6F1FF` | checklist rows |
| `purple` | `#5B3FD6` | links, checkbox accent |
| **Normal** | `#C9F2DD` (text `#24513B`) | band: mint |
| **Elevated** | `#FFD24A`, deco circles `#FFB72E` / `#FFE59A` | band: sunny yellow |
| **High** | `#FF6B57`, ring track `#FFE1DB`; text on it `#1B1530` | band: coral (never white text on coral) |

- **Radius:** hero 32px, cards 28px, chips and pills 999px, inner tiles 20px. Card padding 24px. Grid gap 18px.
- **Fonts:** **Unbounded** (700/800) for display (hero word, card titles, big numbers); **Outfit** (400–700) for everything else. Load both from Google Fonts in the injected CSS.
- **Sizes:** hero word `clamp(46px, 6vw, 76px)`, line-height 0.95, letter-spacing −0.04em. Big numbers 50px. Card titles 18px. Body 15–16px. Nothing under 13px.
- `.streamlit/config.toml`: `base = "light"`, `backgroundColor = "#FBF6EE"`, `primaryColor = "#5B3FD6"`, `textColor = "#1B1530"`, `secondaryBackgroundColor = "#FFFFFF"`.

**Injected CSS** (`theme.inject()`, called once per page):
- Hide the Streamlit chrome: header, toolbar, Deploy button, hamburger menu, footer and sidebar.
- Max content width 1280px, page padding about 28px/24px.
- Restyle widgets to match:
  - buttons as pills (primary in ink with white text, secondary in white with a border)
  - text inputs rounded (999px), 50px tall, white, no harsh outline
  - checkboxes in the purple accent
  - file uploader as a rounded dashed lilac box
  - expanders as a rounded white card
- Style bento cards made with `st.container(key="…")` through the `.st-key-<key>` class Streamlit adds. Use that for any card that holds real widgets.

## 2. Components (`app/components.py`)

Small functions that return HTML strings, rendered with `st.html(...)`:
- `top_bar(hospital_name, data_to)`: logo mark (a navy rounded square with a yellow rising-line SVG), the `fluwatch` wordmark in Unbounded, and pills for the hospital name (lilac) and "Data to 25 Oct" (white).
- `hero(forecast)`: the coloured card. See 4.1.
- `ring(pct, label)`: an SVG donut (coral on `#FFE1DB`), the % in the centre in Unbounded, and a "2 in 5" style caption (fraction rounding as in the earlier fix: 29% → "about 3 in 10", 42% → "about 2 in 5").
- `stat_card(title, big, sub, tone)`: e.g. visits "29–49".
- `sparkline(series, lines, forecast)`: the inline SVG from section 4.2.
- `chips(items, highlight_index)`: the reason pills on the dark card.
- `report_card(backtest)`, `confidence_card(conf)`.

Navigation uses `st.navigation(..., position="hidden")` plus a **custom pill nav** under the top bar, made of `st.page_link` items styled as pills (the active one filled in ink).

## 3. Pages

| Pill | Page | Content |
|---|---|---|
| **Forecast** (home) | `forecast.py` | the bento screen (section 4) |
| **Your data** | `your_data.py` | workspace, upload / add a week, data check (section 5) |
| **How it works** | `how_it_works.py` | data origin, own lines, models, evidence (section 6) |

- **Prepare** (Phase 3) and **Help desk** (Phase 4) pills are added when those exist. **No placeholder pages and no "coming soon".**
- The legacy US-state pages stay reachable only from a small "Legacy views" link at the bottom of How it works.

## 4. Forecast page: the bento

Layout with Streamlit columns. They stack automatically on phones, so check that 390px reads well:

```
Row A:  [ HERO (tall) ]  [ ring | visits ]
                         [ sparkline     ]
Row B:  [ why (dark), span 2 ] [ report card ] [ confidence ]
Row C:  [ prep this week     ] [ your data health        ]
```

- **Row A:** `st.columns(2)`. The left column holds the hero, stretched to the right column's height (min-height about 500px). The right column holds `st.columns(2)` (ring, visits) and then the sparkline card.
- **Row B:** `st.columns([2, 1, 1])`.
- **Row C:** `st.columns(2)`.

### 4.1 Hero (the bold splash)
- **Background = the predicted band colour for next week.** Two soft decorative circles (darker and lighter tints of the same band) sit in the top-right and bottom-right corners, behind the content.
- A dark pill at the top: "Next week · 1–7 Nov".
- The giant band word: **Normal / Elevated / High**.
- One line, chosen by band and trend:

| Band | Trend | Line |
|---|---|---|
| Normal | any | "Flu is quiet at your hospital. Business as usual." |
| Elevated | rising | "Flu is climbing at your hospital. Time to get ready." |
| Elevated | falling | "Flu is easing, but still above your normal." |
| High | any | "Flu is high at your hospital. Time for your surge plan." |

- Three tiles at the bottom: **Now** (band) · **Next week** (dark tile, "89% sure" in the band colour) · **In 2 weeks** (band + ↗/↘/→ from the h2 vs h1 probabilities).
- **Other states:**
  - **Not enough history:** lilac hero, "Not enough history yet", and "Add N more weeks to unlock forecasts". Show the sparkline only, with no ring or visits.
  - **Blocked data:** white hero with a coral border, "Your data needs a fix", and a button to *Your data*.
  - **Reduced or Low confidence:** the normal hero, plus a small white pill on it: "Estimated lines".

### 4.2 Sparkline card
- Title: "Last 12 weeks + what's next", with "Full history →" opening an expander that holds the existing full chart.
- SVG with viewBox 0 0 560 170, scaled to the data:
  - the last 12 weeks as a navy line (4px, round joins), with the last point as a solid dot
  - the normal line as dashed amber `#E0A800`, the High line as dashed coral
  - **forecast zone:** a rounded rect in the predicted band's colour at 55% opacity, covering the 2 future weeks between that band's lines, with 2 hollow dots and a dotted connector
- A small text legend under it (13px).

### 4.3 Other cards
- **Ring:** "Chance of High in 2 weeks" + `ring()`.
- **Visits (lilac):** "Flu-like visits next week", the big range "29–49", and "out of about 1,000 total visits".
- **Why (dark ink card):** "Why we think so" + 2–3 chips built from the forecast's features, each 6 words or fewer, e.g. "Dipped a little this week", "69% of the way to your High line", "Country-wide flu is rising" (the most important chip is highlighted in yellow).
- **Report card (mint):** "Report card", "If you'd used FluWatch last season", then 3 rows: weeks called right %, rises called early x/y, false alarms.
  - Under about 20 backtest weeks, show "Too few weeks to judge yet" instead.
- **Confidence (white):** a large pill (High = mint, Reduced = yellow, Low = coral-tint) + one line of reason.
- **Prep this week (white):** the 3–4 readiness items for the predicted tier from `guidance.py`, as real `st.checkbox` widgets styled as lilac rows, with a progress count "1 of 3 done" (kept in session state). Item text stays short.
- **Your data health (white):** "Your data", then "All checks passed" (mint chip) or the count of warnings (yellow chip), "160 weeks · last week 25 Oct", and buttons **"Add this week"** and **"Upload file"**, both going to *Your data*.

## 5. Your data page
Same look: cream page, white cards.
- **Workspace card:** hospital name input, plus "Open or create" and "Load a demo hospital" (pills to choose Demo General or Demo Urgent Care).
- **Add data card:**
  - tabs "Add one week" (date, flu-like visits, total visits, then a primary button) and "Upload file" (the styled uploader plus a "Download template" link)
  - one line: "Weekly totals only, never patient data."
- **Data check card:**
  - a big status chip ("All good" in mint, "N warnings" in yellow, or "Needs a fix" in coral)
  - then each item as a row with a small icon, a plain one-line message and the affected weeks
  - blocking items first
- **Your history:** the full chart (existing), in a card.

## 6. How it works page
Short cards, each with a title, 2–3 lines and one small visual:
1. **Your own lines:** a simple diagram of a season curve with the normal and High lines.
2. **What we predict:** Normal / Elevated / High for 1–2 weeks, plus a visits range.
3. **How we tested it:**
   - big numbers: "Works on places it never saw", "beats copy-last-week"
   - a link to the Phase 1 report numbers
4. **Data origin:** trained and tested on CDC ILINet, the largest open weekly dataset of exactly these two numbers. Then the India path (WHO FluNet India weekly, IDSP syndromic reporting).
5. **Limits:** 1–2 weeks of warning, demo hospitals are simulated, country-level signal, planning support only.

Plus a small "Legacy views" link at the bottom.

## 7. Done when
- The Forecast page for **Demo General** matches `docs/mockup.png` in structure, colours and fonts, with real numbers.
- **Demo Urgent Care** shows the "Estimated lines" pill and its report-card fallback.
- A crafted file with **< 1 season** shows the "Not enough history" hero, and a **bad file** shows the "Needs a fix" hero.
- Screenshots with Playwright at **1440px and 390px** for those 4 cases, saved to `docs/screens/`, with nothing overlapping or cut off. Fix anything that breaks.
- All tests pass, including the no-place-names test extended to the new strings.
- Streamlit chrome hidden, no sidebar, no "coming soon" anywhere.
- Commit: "UI v4: pastel bento redesign".
