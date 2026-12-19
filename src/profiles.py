"""Disease profiles: every disease-specific choice in ONE place.

The pipeline code (lines, features, experiments) never hard-codes anything about flu.
It reads it from a DiseaseProfile. To add RSV or dengue later you add a new profile here
(its own signal, season start, quiet-week rule and line settings), not new code.

The FLU values below are exactly the ones the project has always used (they used to live in
config.py, which now reads them from here), so the labelling maths does not change.
"""
from dataclasses import dataclass, field


def percent_of_visits(ili_visits, total_visits):
    """Weekly signal = flu-like visits as a % of all visits (what ILINet calls %ILI, unweighted)."""
    return ili_visits / total_visits * 100


@dataclass(frozen=True)
class DiseaseProfile:
    name: str
    signal: object                      # function(ili_visits, total_visits) -> weekly signal
    signal_label: str                   # how to describe the signal in plain words
    season_start_week: int              # week 40 -> a season runs week 40 to week 39 of next year

    # ----- quiet ("non-flu") weeks, from NATIONAL lab data -----
    nonflu_share: float                 # a quiet week has < this share of the season's positive tests
    min_quiet_run: int                  # ... and is part of a run of at least this many such weeks

    # ----- periods left out of the history used for the lines -----
    peak_exclude: tuple                 # seasons not used for the High line (no real peak)
    epi_exclude: tuple                  # seasons not used for the epidemic line (distorted baseline)
    quiet_exclude_weeks: tuple          # (season, from_week, to_week) removed from quiet weeks

    # ----- line parameters -----
    epi_seasons: int                    # epidemic line uses the previous N usable seasons
    epi_sd: float                       # epidemic line = mean + epi_sd x SD of quiet weeks
    min_quiet_weeks: int                # need at least this many quiet weeks for the epidemic line
    high_seasons: int                   # High line uses the peaks of the previous N seasons
    high_percentile: float              # High line = this percentile of the fitted log-peak curve
    min_peaks: int                      # need at least this many past peaks for the High line
    safety_factor: float                # High line >= safety_factor x epidemic line

    # ----- provisional lines (a hospital with too little history for the full rule; Phase 2) -----
    provisional_min_quiet_weeks: int = 12   # relaxed from min_quiet_weeks
    typical_line_gap: float = 2.0           # High = E x this; median high_thr / epi_thr in the training data

    # ----- forecasting -----
    horizons: tuple = (1, 2)            # weeks ahead
    context_features: tuple = ()        # national signals added to every location's features
    band_names: tuple = ("Low", "Medium", "High")                      # internal names (unchanged)
    display_names: dict = field(default_factory=dict)                  # names shown to users


FLU = DiseaseProfile(
    name="flu",
    signal=percent_of_visits,
    signal_label="% of visits for influenza-like illness",
    season_start_week=40,

    nonflu_share=0.02,
    min_quiet_run=2,

    peak_exclude=("2020-21",),                    # COVID season: almost no flu
    epi_exclude=("2020-21", "2021-22"),           # COVID-distorted baselines
    quiet_exclude_weeks=("2019-20", 10, 39),      # Mar-Sep 2020 excluded from quiet weeks

    epi_seasons=3,
    epi_sd=2,
    min_quiet_weeks=20,
    high_seasons=5,
    high_percentile=0.40,
    min_peaks=3,
    safety_factor=1.25,

    provisional_min_quiet_weeks=12,
    # Median of high_thr / epi_thr over all 644 state-seasons with both lines, seasons 2013-14 to 2025-26
    # (computed by phase1.typical_line_gap; a test checks this number still matches the data).
    typical_line_gap=2.024,

    horizons=(1, 2),
    context_features=("nat_ili", "nat_ili_diff1", "nat_pct_pos", "nat_pct_pos_diff1"),
    band_names=("Low", "Medium", "High"),
    display_names={"Low": "Normal", "Medium": "Elevated", "High": "High"},
)
