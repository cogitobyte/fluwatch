"""How it works: plain explanation of the hospital forecast, and where the model's training data comes from."""
import streamlit as st

st.markdown("""
### What FluWatch does for a hospital

1. **You upload weekly totals**: flu-like visits and all visits, one row per week. No patient data.
2. **It checks the data**: problems that would make a forecast wrong (duplicate weeks, impossible numbers,
   patient-level rows) stop the forecast; smaller issues are shown as warnings.
3. **It sets your own lines** from your past seasons:
   - **Epidemic line**: above it, flu-like visits are higher than your usual quiet-season level.
   - **High line**: about as high as a typical peak in your past seasons.
   - The bands are **Normal** (below the epidemic line), **Elevated** (between the lines) and **High**.
   - With 3 or more seasons, your lines follow the full rule (**High** confidence). With 1-2 seasons they are
     estimated (**Reduced** confidence). With less, there is no forecast yet.
4. **It forecasts the next 1-2 weeks**: the chance of each band and the expected number of flu-like visits.
5. **It shows a backtest**: how its forecasts would have done on your own past weeks.

### Where the model comes from

The forecasting model was trained and tested on **CDC ILINet**, the weekly influenza-like-illness surveillance
network of the United States: the largest open weekly dataset of this kind (2010 to 2026). It never learns
*where* a series comes from: it only sees how a location's flu-like share compares with that location's own
lines, so it can be used for a hospital it has never seen. In testing on locations it had never seen, it beat
the simple "same as this week" forecast.

The **country-level flu signal** used in the forecast also comes from the same US surveillance data. For use in
India it would be replaced by Indian country-level data, for example WHO FluNet (India, weekly) and ILI-type
syndromic reporting.

### Limits

- Population-level planning support only. **Not a diagnostic tool** and not a pandemic prediction.
- Small hospitals have noisier weekly numbers, so their forecasts are less accurate.
- Flu-like illness also includes other viruses (for example COVID-19 and RSV), which can cause false alarms.
- The demo hospitals are built from real public surveillance data scaled to hospital size; they are not real
  hospitals.
""")
