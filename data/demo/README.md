# Demo hospitals

Demo data, built from real CDC ILINet regional data, scaled to hospital size. Not a real hospital.

| File | Display name | Size | Flu-like share | History |
|---|---|---|---|---|
| `demo_general_hospital.csv` | Demo General Hospital | ~1,000 visits/week | same as source | 2022-23 to 2026-10-25 |
| `demo_urgent_care.csv` | Demo Urgent Care | ~600 visits/week | source x 1.4 (ER-heavy) | 2025-26 to 2026-10-25 |

- **Source region (internal only, never shown in the app):** West Virginia (CDC ILINet state-level counts).
- **Method:** binomial thinning (`src/simulate.py: thin_to_hospital`): weekly total visits ~ Poisson(size),
  flu-like visits ~ Binomial(total visits, source flu-like share x scale). Fixed seeds: Demo General Hospital 2022, Demo Urgent Care 2025.
- **Country-level snapshot:** each demo is pinned to `<demo>_national.csv`, the country-level data it was built
  with (latest week 2026-10-25), so the demo's confidence doesn't depend on the date or on internet access.
- **Backtest model:** `models/flu/backtest_demo_h1/h2.joblib`, trained without the source region and only on
  seasons before 2023-24, so the demo backtest never uses a model that saw this data.
- Rebuild: `python run.py demo-data` (built 2026-12-20).
