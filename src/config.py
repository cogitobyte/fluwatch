"""All settings in one place, so every other file uses the same values.

If you want to change a rule (e.g. the 40th percentile or the 1.25 safety factor),
change it HERE and re-run the pipeline. Nothing else needs editing.
"""
from pathlib import Path

# ---------- folders ----------
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
MODEL_DIR = ROOT / "models"
PHASE1_DIR = PROCESSED_DIR / "phase1"        # Phase 1 experiment results (location-free model)
REPORTS_DIR = ROOT / "reports"

ILI_FILE = RAW_DIR / "ILINet.csv"
LAB_OLD_FILE = RAW_DIR / "ICL_NREVSS_Combined_prior_to_2015_16.csv"
LAB_NEW_FILE = RAW_DIR / "ICL_NREVSS_Clinical_Labs.csv"

# ---------- country-level (national) data for hospitals: src/national.py ----------
NATIONAL_FILE = PROCESSED_DIR / "national.csv"                 # bundled weekly country-level signal
NATIONAL_CACHE = RAW_DIR / "national_cache.csv"                # fetched weeks, derived country-level rows
NATIONAL_CACHE_LOCATIONS = RAW_DIR / "national_cache_locations.csv"   # fetched per-location ILINet rows
NATIONAL_CACHE_LAB = RAW_DIR / "national_cache_lab.csv"        # fetched national clinical-lab rows
NATIONAL_CACHE_META = RAW_DIR / "national_cache_meta.json"     # when we last tried to fetch
# CMU Delphi Epidata. These are LEGACY endpoints being phased out (V5 replacements: fluview_ilinet,
# fluview_resp_lab_clinical). All fetching lives in src/national.py, so only these lines need changing.
DELPHI_BASE_URL = "https://api.delphi.cmu.edu/epidata/"
DELPHI_ILINET = "fluview"
DELPHI_CLINICAL_LAB = "fluview_clinical"
DELPHI_RETRY_HOURS = 6                                          # don't re-ask for weeks that weren't published yet

# ---------- hospitals (Phase 2) ----------
HOSPITALS_DIR = ROOT / "data" / "hospitals"                    # one folder per hospital workspace (git-ignored)
DEMO_DIR = ROOT / "data" / "demo"
TEMPLATES_DIR = ROOT / "data" / "templates"

# ---------- labelling rule ----------
# The rule now lives in the disease profile (src/profiles.py) so that a new disease only needs a
# new profile. These names are kept so older code (train.py, predict.py, the app) still works.
from .profiles import FLU as PROFILE

NONFLU_SHARE = PROFILE.nonflu_share          # a "non-flu" week has < 2% of the season's flu-positive tests
EPI_SEASONS = PROFILE.epi_seasons            # epidemic line uses the previous 3 usable seasons
EPI_SD = PROFILE.epi_sd                      # epidemic line = mean + 2 SD of non-flu weeks
MIN_QUIET_WEEKS = PROFILE.min_quiet_weeks    # need at least 20 quiet weeks to trust the epidemic line
HIGH_SEASONS = PROFILE.high_seasons          # High line uses the peaks of the previous 5 seasons
HIGH_PERCENTILE = PROFILE.high_percentile    # High = 40th percentile of the fitted (log) peak curve
MIN_PEAKS = PROFILE.min_peaks                # need at least 3 past peaks
SAFETY_FACTOR = PROFILE.safety_factor        # High line must be at least 1.25 x epidemic line

COVID_SEASON = PROFILE.peak_exclude[0]       # almost no flu: excluded from history
EPI_EXCLUDE = PROFILE.epi_exclude            # COVID-distorted baselines
COVID_WEEKS = PROFILE.quiet_exclude_weeks    # Mar-Sep 2020 excluded from quiet weeks

# ---------- modelling ----------
HORIZONS = list(PROFILE.horizons)             # predict 1 and 2 weeks ahead
EXCLUDE_FROM_MODELLING = ["2020-21"]          # plus the current, incomplete season (found automatically)
ROLLING_SEASONS = ["2016-17", "2017-18", "2018-19", "2019-20", "2021-22", "2022-23"]
FINAL_TEST = ["2023-24", "2024-25", "2025-26"]
RANDOM_STATE = 42

FEATURE_COLS = [
    "ili", "ili_lag1", "ili_lag2", "ili_lag3", "ili_lag4",          # recent weeks
    "ili_diff1", "ili_diff2",                                        # rising / falling
    "ili_roll3_mean", "ili_roll3_max", "ili_roll4_std",              # recent average / max / wobble
    "ratio_to_epi", "ratio_to_high", "label_now",                    # closeness to the lines
    "week_of_season", "woy_sin", "woy_cos",                          # time of year
    "nat_ili", "nat_ili_diff1", "nat_pct_pos", "nat_pct_pos_diff1",  # national picture
]
CAT_COLS = ["state"]
BANDS = ["Low", "Medium", "High"]
