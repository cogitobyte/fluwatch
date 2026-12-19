"""Simulating a hospital from a state's counts ("binomial thinning").

A whole state reports ~12,000 visits a week to ILINet; a single hospital might see ~1,000.
With fewer visits the weekly %ILI is much noisier, purely by chance. To test the model on
hospital-sized data we "thin" a real state down to hospital size:

    total visits       ~ Poisson(weekly_total)                  about the target size each week
    flu-like visits    ~ Binomial(total visits, p)              p = the state's flu-like share that week
                                                                    (ILITOTAL / TOTAL PATIENTS) x share_scale

On average the hospital's %ILI follows the state's real curve, but with realistic small-site noise.
`share_scale` shifts the hospital's level up or down (0.7 ~ a GP clinic, 1.5 ~ an ER-heavy hospital)
while keeping the same epidemic timing.

Reusable: Phase 2 builds the clearly labelled *Demo General Hospital* with this function.
"""
import numpy as np
import pandas as pd

from .profiles import FLU


def thin_to_hospital(state_counts, weekly_total=1000, seed=0, share_scale=1.0, profile=FLU):
    """Return a copy of `state_counts` with simulated hospital columns.

    state_counts : rows with the raw ILINet counts `ili_visits` (ILITOTAL) and `patients` (TOTAL PATIENTS)
    weekly_total : the hospital's average number of visits per week
    seed         : random seed, so every simulation can be reproduced exactly
    share_scale  : multiply the flu-like share (1.0 = same level as the state)

    Adds: hosp_total, hosp_ili_visits, signal (the hospital's weekly %ILI, via the profile's signal formula).
    Weeks where the state's counts are missing stay missing.
    """
    rng = np.random.default_rng(seed)
    out = state_counts.copy()
    share = (out["ili_visits"] / out["patients"]).to_numpy(dtype=float) * share_scale
    ok = np.isfinite(share) & (out["patients"].to_numpy(dtype=float) > 0)

    total = np.full(len(out), np.nan)
    ili = np.full(len(out), np.nan)
    total[ok] = rng.poisson(weekly_total, ok.sum())
    total[ok] = np.maximum(total[ok], 1)                              # at least one visit
    ili[ok] = rng.binomial(total[ok].astype(int), np.clip(share[ok], 0, 1))

    out["hosp_total"] = total
    out["hosp_ili_visits"] = ili
    out["signal"] = profile.signal(pd.Series(ili, index=out.index), pd.Series(total, index=out.index))
    return out
