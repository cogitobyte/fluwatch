# Phase 1 results: location-free model

_Generated automatically by `python run.py phase1` on 2026-12-19. Do not edit by hand: re-run to refresh._

- Disease profile: **flu**. Locked test seasons: 2023-24, 2024-25, 2025-26. Rolling validation seasons: 2016-17, 2017-18, 2018-19, 2019-20, 2021-22, 2022-23.
- Location-free features (21): `rel`, `rel_lag1`, `rel_lag2`, `rel_lag3`, `rel_lag4`, `rel_high`, `rel_diff1`, `rel_diff2`, `pct_change1`, `rel_roll3_mean`, `rel_roll3_max`, `rel_roll4_std`, `line_gap`, `label_now`, `week_of_season`, `woy_sin`, `woy_cos`, `nat_ili`, `nat_ili_diff1`, `nat_pct_pos`, `nat_pct_pos_diff1`.
- *Jumps into High* = weeks that are not High now but are High h weeks later. *False High alarms* = High predicted, not High in reality.

## Summary in plain English

1. Removing location identity: on the locked test the location-free model scores macro-F1 0.856 (1 week) / 0.789 (2 weeks) against 0.855 / 0.790 for the current state model, a change of +0.001 / -0.001.
2. On states it never saw (leave-states-out) it scores 0.851 / 0.774 against 0.816 / 0.699 for persistence (1 / 2 weeks), i.e. +0.035 / +0.075; it transfers to new locations.
3. Noise from a small site: 1-week macro-F1 falls from 0.851 (whole state) to 0.821 at 3,000, 0.769 at 1,000, 0.720 at 500 visits/week (persistence: 0.789, 0.741, 0.695).
4. History length (1,000 visits/week, 1 week ahead): with 1-2 seasons the rule can't make the hospital's own lines, so its state's lines are used; that scores 0.759 when the hospital's level matches its state but 0.690 at x0.7 and 0.564 at x1.5. With 3 seasons it gets its own lines (98% of the time) and scores 0.735 / 0.766 / 0.789 (x0.7 / x1.0 / x1.5), against 0.744 / 0.773 / 0.799 with full history.
5. Own lines remove the level problem: the spread across levels shrinks from 0.194 (state lines) to 0.054 (3 own seasons); the small gap left follows the number of flu-like visits (fewer at x0.7, so noisier, as in test C).

**Recommended minimum history for a hospital:** **3 usable season(s)** of weekly data (rule: the smallest history whose macro-F1 is within 0.02 of full history at every level, for both horizons). Fewer seasons rely on the state's lines and are only safe if the hospital's %ILI level matches its state's.

## Hyperparameters (chosen by rolling validation)

Each model's setting with the best mean macro-F1 over the 6 rolling seasons. The deployed family is the one with the best rolling macro-F1 averaged over both horizons: **Random forest**.

| h | model | chosen setting | macro_F1 | High_recall | F1_High |
|---|---|---|---|---|---|
| 1 | Gradient boosting | {"learning_rate": 0.05, "max_depth": null} | 0.83 | 0.781 | 0.781 |
| 1 | Logistic regression | {"C": 0.1} | 0.823 | 0.82 | 0.771 |
| 1 | Persistence |  | 0.815 | 0.754 | 0.754 |
| 1 | Random forest | {"min_samples_leaf": 5, "max_depth": null} | 0.834 | 0.786 | 0.78 |
| 2 | Gradient boosting | {"learning_rate": 0.1, "max_depth": 4} | 0.753 | 0.717 | 0.66 |
| 2 | Logistic regression | {"C": 0.1} | 0.754 | 0.69 | 0.658 |
| 2 | Persistence |  | 0.729 | 0.636 | 0.636 |
| 2 | Random forest | {"min_samples_leaf": 5, "max_depth": null} | 0.763 | 0.675 | 0.668 |

## A. Locked test, all states

*Does removing location identity cost accuracy?* All models are scored on exactly the same state-weeks.

| h | model | macro-F1 | High recall | jumps into High caught | false High alarms |
|---|---|---|---|---|---|
| 1 | Persistence | 0.82 | 0.72 | 0 / 137 | 137 |
| 1 | Seasonal naive | 0.553 | 0.325 | 49 / 137 | 444 |
| 1 | State model GB (current) | 0.855 | 0.863 | 86 / 137 | 148 |
| 1 | Location-free Logistic regression | 0.839 | 0.879 | 82 / 137 | 204 |
| 1 | Location-free Random forest | 0.856 | 0.828 | 60 / 137 | 133 |
| 1 | Location-free Gradient boosting | 0.857 | 0.875 | 86 / 137 | 153 |
| 2 | Persistence | 0.705 | 0.526 | 0 / 232 | 232 |
| 2 | Seasonal naive | 0.554 | 0.325 | 86 / 232 | 443 |
| 2 | State model GB (current) | 0.79 | 0.777 | 143 / 232 | 242 |
| 2 | Location-free Logistic regression | 0.756 | 0.742 | 110 / 232 | 334 |
| 2 | Location-free Random forest | 0.789 | 0.734 | 111 / 232 | 234 |
| 2 | Location-free Gradient boosting | 0.785 | 0.826 | 159 / 232 | 280 |

Per-class precision (P), recall (R) and F1:

| h | model | P Low | R Low | F1 Low | P Medium | R Medium | F1 Medium | P High | R High | F1 High |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Persistence | 0.961 | 0.961 | 0.961 | 0.779 | 0.78 | 0.779 | 0.72 | 0.72 | 0.72 |
| 1 | Seasonal naive | 0.899 | 0.862 | 0.88 | 0.469 | 0.505 | 0.486 | 0.264 | 0.325 | 0.291 |
| 1 | State model GB (current) | 0.987 | 0.934 | 0.96 | 0.757 | 0.869 | 0.809 | 0.74 | 0.863 | 0.797 |
| 1 | Location-free Logistic regression | 0.988 | 0.932 | 0.959 | 0.75 | 0.838 | 0.792 | 0.678 | 0.879 | 0.766 |
| 1 | Location-free Random forest | 0.981 | 0.947 | 0.964 | 0.779 | 0.856 | 0.816 | 0.753 | 0.828 | 0.789 |
| 1 | Location-free Gradient boosting | 0.988 | 0.933 | 0.96 | 0.759 | 0.868 | 0.81 | 0.737 | 0.875 | 0.8 |
| 2 | Persistence | 0.937 | 0.936 | 0.937 | 0.653 | 0.654 | 0.654 | 0.526 | 0.526 | 0.526 |
| 2 | Seasonal naive | 0.899 | 0.866 | 0.882 | 0.474 | 0.506 | 0.489 | 0.264 | 0.325 | 0.291 |
| 2 | State model GB (current) | 0.983 | 0.91 | 0.945 | 0.682 | 0.808 | 0.74 | 0.611 | 0.777 | 0.684 |
| 2 | Location-free Logistic regression | 0.981 | 0.912 | 0.945 | 0.669 | 0.756 | 0.71 | 0.521 | 0.742 | 0.612 |
| 2 | Location-free Random forest | 0.974 | 0.933 | 0.953 | 0.719 | 0.784 | 0.75 | 0.605 | 0.734 | 0.664 |
| 2 | Location-free Gradient boosting | 0.987 | 0.895 | 0.939 | 0.662 | 0.808 | 0.728 | 0.591 | 0.826 | 0.689 |

## B. Leave-states-out ("new hospital" test)

*Does it work on a location it never saw?* 5 folds of states (GroupKFold by state, fixed seed 42). Each fold trains on the training seasons of the other states only and is tested on the locked test seasons of its held-out states. Mean ± SD across folds; persistence is scored on the same rows.

*Note:* the hyperparameters were chosen with rolling validation using all states' validation seasons (never the test seasons), so the held-out states' **validation** seasons did influence the chosen settings. Their test seasons never did.

| h | model | macro-F1 | High recall | F1 Low | F1 Medium | F1 High | jumps into High caught | false High alarms |
|---|---|---|---|---|---|---|---|---|
| 1 | Location-free Random forest | 0.851 ± 0.030 | 0.822 ± 0.038 | 0.964 | 0.81 | 0.778 | 60 / 137 | 138 |
| 1 | Persistence | 0.816 ± 0.018 | 0.713 ± 0.047 | 0.961 | 0.775 | 0.713 | 0 / 137 | 137 |
| 2 | Location-free Random forest | 0.774 ± 0.025 | 0.700 ± 0.064 | 0.952 | 0.735 | 0.635 | 101 / 232 | 243 |
| 2 | Persistence | 0.699 ± 0.018 | 0.512 ± 0.080 | 0.936 | 0.649 | 0.512 | 0 / 232 | 232 |

Difference location-free minus persistence (macro-F1, mean ± SD across folds): h1: +0.035 ± 0.013; h2: +0.075 ± 0.011

Folds (held-out states):

- Fold 1: Arkansas, District of Columbia, Illinois, Louisiana, Minnesota, Nevada, New York City, Oregon, South Dakota, Virgin Islands, Wyoming
- Fold 2: Arizona, Delaware, Idaho, Kentucky, Michigan, Nebraska, New York, Oklahoma, South Carolina, Vermont, Wisconsin
- Fold 3: Alaska, Connecticut, Hawaii, Kansas, Massachusetts, Montana, New Mexico, Ohio, Rhode Island, Utah, West Virginia
- Fold 4: Alabama, Colorado, Georgia, Iowa, Maryland, Missouri, New Jersey, North Dakota, Puerto Rico, Texas, Washington
- Fold 5: California, Florida, Indiana, Maine, Mississippi, New Hampshire, North Carolina, Pennsylvania, Tennessee, Virginia

## C. Small-hospital noise test

*How much does accuracy drop for a small site?* The held-out states of each B fold are thinned to hospital size (binomial thinning, 5 seeds); lines, bands and features are rebuilt from the thinned series and the fold's model (which never saw that state) predicts. Main score: against the thinned series' **own** band (what the hospital would see). Extra column: against the **true state band**. Mean ± SD across folds × seeds; the *state (no thinning)* rows repeat B.

| h | visits / week | model | macro-F1 | High recall | F1 Low | F1 Medium | F1 High | jumps into High caught | false High alarms | macro-F1 vs true state band |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 500 | Location-free | 0.720 ± 0.017 | 0.654 ± 0.043 | 0.93 | 0.621 | 0.609 | 42 / 168 | 190 | 0.774 ± 0.021 |
| 1 | 500 | Persistence | 0.695 ± 0.019 | 0.568 ± 0.057 | 0.927 | 0.589 | 0.568 | 0 / 168 | 168 | 0.733 ± 0.017 |
| 1 | 1000 | Location-free | 0.769 ± 0.028 | 0.731 ± 0.054 | 0.94 | 0.686 | 0.682 | 52 / 155 | 175 | 0.806 ± 0.025 |
| 1 | 1000 | Persistence | 0.741 ± 0.025 | 0.633 ± 0.064 | 0.937 | 0.654 | 0.633 | 0 / 155 | 155 | 0.766 ± 0.020 |
| 1 | 3000 | Location-free | 0.821 ± 0.024 | 0.789 ± 0.034 | 0.953 | 0.761 | 0.749 | 52 / 141 | 145 | 0.837 ± 0.019 |
| 1 | 3000 | Persistence | 0.789 ± 0.017 | 0.688 ± 0.049 | 0.951 | 0.728 | 0.688 | 0 / 141 | 141 | 0.801 ± 0.016 |
| 1 | state (no thinning) | Location-free | 0.851 ± 0.030 | 0.822 ± 0.038 | 0.964 | 0.81 | 0.778 | 60 / 137 | 138 |  |
| 1 | state (no thinning) | Persistence | 0.816 ± 0.018 | 0.713 ± 0.047 | 0.961 | 0.775 | 0.713 | 0 / 137 | 137 |  |
| 2 | 500 | Location-free | 0.680 ± 0.023 | 0.600 ± 0.082 | 0.923 | 0.588 | 0.527 | 76 / 219 | 260 | 0.728 ± 0.017 |
| 2 | 500 | Persistence | 0.622 ± 0.023 | 0.433 ± 0.084 | 0.913 | 0.52 | 0.433 | 0 / 219 | 219 | 0.654 ± 0.017 |
| 2 | 1000 | Location-free | 0.718 ± 0.028 | 0.653 ± 0.069 | 0.934 | 0.648 | 0.574 | 88 / 222 | 265 | 0.751 ± 0.026 |
| 2 | 1000 | Persistence | 0.656 ± 0.022 | 0.470 ± 0.085 | 0.921 | 0.577 | 0.47 | 0 / 222 | 222 | 0.676 ± 0.023 |
| 2 | 3000 | Location-free | 0.758 ± 0.021 | 0.701 ± 0.066 | 0.944 | 0.704 | 0.625 | 101 / 224 | 247 | 0.773 ± 0.019 |
| 2 | 3000 | Persistence | 0.687 ± 0.014 | 0.507 ± 0.063 | 0.931 | 0.623 | 0.507 | 0 / 224 | 224 | 0.696 ± 0.018 |
| 2 | state (no thinning) | Location-free | 0.774 ± 0.025 | 0.700 ± 0.064 | 0.952 | 0.735 | 0.635 | 101 / 232 | 243 |  |
| 2 | state (no thinning) | Persistence | 0.699 ± 0.018 | 0.512 ± 0.080 | 0.936 | 0.649 | 0.512 | 0 / 232 | 232 |  |

## D. Short-history test

*How much history does a hospital need to upload?* Thinned held-out states (1,000 visits/week, 5 seeds). With 1, 2 or 3 seasons the lines come from only the most recent k **usable** seasons of the hospital's own series (COVID-excluded seasons are skipped); where the rule can't make both lines the **state's lines** are used instead. *Level* multiplies the hospital's flu-like share (0.7 ≈ GP clinic, 1.5 ≈ ER-heavy hospital). The right answer is always the band under the hospital's own full-history lines. All cases are scored on the same rows.

*Reading the table:* 1 and 2 seasons give identical numbers because both always fall back to the state's lines (the rule needs 3 usable seasons). *Jumps into High* are counted from the band the hospital sees **now** under the lines it was given, so their total differs between cases.

Share of hospital-seasons that fell back to state lines: 1 season(s): 100%; 2 season(s): 100%; 3 season(s): 2%; full history: 0%.

| h | history | level | model | macro-F1 | High recall | F1 Low | F1 Medium | F1 High | jumps into High caught | false High alarms |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 season(s) | 0.7 | Location-free | 0.690 ± 0.009 | 0.384 ± 0.020 | 0.937 | 0.61 | 0.523 | 45 / 299 | 35 |
| 1 | 1 season(s) | 0.7 | Persistence | 0.635 ± 0.008 | 0.295 ± 0.020 | 0.928 | 0.542 | 0.435 | 0 / 299 | 26 |
| 1 | 2 season(s) | 0.7 | Location-free | 0.690 ± 0.009 | 0.384 ± 0.020 | 0.937 | 0.61 | 0.523 | 45 / 299 | 35 |
| 1 | 2 season(s) | 0.7 | Persistence | 0.635 ± 0.008 | 0.295 ± 0.020 | 0.928 | 0.542 | 0.435 | 0 / 299 | 26 |
| 1 | 3 season(s) | 0.7 | Location-free | 0.735 ± 0.010 | 0.555 ± 0.021 | 0.934 | 0.665 | 0.607 | 52 / 230 | 116 |
| 1 | 3 season(s) | 0.7 | Persistence | 0.702 ± 0.009 | 0.458 ± 0.018 | 0.931 | 0.632 | 0.542 | 0 / 230 | 98 |
| 1 | full | 0.7 | Location-free | 0.744 ± 0.007 | 0.693 ± 0.018 | 0.934 | 0.648 | 0.651 | 46 / 167 | 185 |
| 1 | full | 0.7 | Persistence | 0.717 ± 0.006 | 0.605 ± 0.018 | 0.931 | 0.615 | 0.605 | 0 / 167 | 167 |
| 2 | 1 season(s) | 0.7 | Location-free | 0.673 ± 0.006 | 0.392 ± 0.010 | 0.934 | 0.602 | 0.485 | 78 / 329 | 95 |
| 2 | 1 season(s) | 0.7 | Persistence | 0.583 ± 0.008 | 0.225 ± 0.013 | 0.916 | 0.501 | 0.332 | 0 / 329 | 56 |
| 2 | 2 season(s) | 0.7 | Location-free | 0.673 ± 0.006 | 0.392 ± 0.010 | 0.934 | 0.602 | 0.485 | 78 / 329 | 95 |
| 2 | 2 season(s) | 0.7 | Persistence | 0.583 ± 0.008 | 0.225 ± 0.013 | 0.916 | 0.501 | 0.332 | 0 / 329 | 56 |
| 2 | 3 season(s) | 0.7 | Location-free | 0.704 ± 0.007 | 0.540 ± 0.008 | 0.93 | 0.639 | 0.542 | 91 / 277 | 192 |
| 2 | 3 season(s) | 0.7 | Persistence | 0.633 ± 0.010 | 0.347 ± 0.015 | 0.918 | 0.573 | 0.411 | 0 / 277 | 145 |
| 2 | full | 0.7 | Location-free | 0.702 ± 0.007 | 0.636 ± 0.013 | 0.93 | 0.617 | 0.559 | 82 / 227 | 271 |
| 2 | full | 0.7 | Persistence | 0.644 ± 0.004 | 0.465 ± 0.012 | 0.918 | 0.55 | 0.465 | 0 / 227 | 227 |
| 1 | 1 season(s) | 1.0 | Location-free | 0.759 ± 0.007 | 0.790 ± 0.021 | 0.931 | 0.67 | 0.675 | 42 / 126 | 238 |
| 1 | 1 season(s) | 1.0 | Persistence | 0.740 ± 0.009 | 0.709 ± 0.023 | 0.931 | 0.647 | 0.641 | 0 / 126 | 217 |
| 1 | 2 season(s) | 1.0 | Location-free | 0.759 ± 0.007 | 0.790 ± 0.021 | 0.931 | 0.67 | 0.675 | 42 / 126 | 238 |
| 1 | 2 season(s) | 1.0 | Persistence | 0.740 ± 0.009 | 0.709 ± 0.023 | 0.931 | 0.647 | 0.641 | 0 / 126 | 217 |
| 1 | 3 season(s) | 1.0 | Location-free | 0.766 ± 0.005 | 0.606 ± 0.015 | 0.94 | 0.706 | 0.651 | 61 / 221 | 110 |
| 1 | 3 season(s) | 1.0 | Persistence | 0.728 ± 0.007 | 0.487 ± 0.018 | 0.937 | 0.672 | 0.574 | 0 / 221 | 90 |
| 1 | full | 1.0 | Location-free | 0.773 ± 0.007 | 0.737 ± 0.023 | 0.94 | 0.693 | 0.687 | 52 / 155 | 175 |
| 1 | full | 1.0 | Persistence | 0.746 ± 0.008 | 0.641 ± 0.019 | 0.937 | 0.66 | 0.641 | 0 / 155 | 155 |
| 2 | 1 season(s) | 1.0 | Location-free | 0.713 ± 0.004 | 0.715 ± 0.009 | 0.927 | 0.632 | 0.579 | 85 / 197 | 326 |
| 2 | 1 season(s) | 1.0 | Persistence | 0.659 ± 0.004 | 0.544 ± 0.013 | 0.916 | 0.569 | 0.492 | 0 / 197 | 288 |
| 2 | 2 season(s) | 1.0 | Location-free | 0.713 ± 0.004 | 0.715 ± 0.009 | 0.927 | 0.632 | 0.579 | 85 / 197 | 326 |
| 2 | 2 season(s) | 1.0 | Persistence | 0.659 ± 0.004 | 0.544 ± 0.013 | 0.916 | 0.569 | 0.492 | 0 / 197 | 288 |
| 2 | 3 season(s) | 1.0 | Location-free | 0.724 ± 0.007 | 0.562 ± 0.012 | 0.934 | 0.673 | 0.563 | 98 / 273 | 188 |
| 2 | 3 season(s) | 1.0 | Persistence | 0.653 ± 0.006 | 0.367 ± 0.013 | 0.921 | 0.603 | 0.433 | 0 / 273 | 141 |
| 2 | full | 1.0 | Location-free | 0.723 ± 0.006 | 0.663 ± 0.015 | 0.934 | 0.653 | 0.582 | 88 / 222 | 265 |
| 2 | full | 1.0 | Persistence | 0.663 ± 0.004 | 0.484 ± 0.011 | 0.921 | 0.581 | 0.484 | 0 / 222 | 222 |
| 1 | 1 season(s) | 1.5 | Location-free | 0.564 ± 0.004 | 0.980 ± 0.005 | 0.829 | 0.392 | 0.471 | 8 / 16 | 965 |
| 1 | 1 season(s) | 1.5 | Persistence | 0.563 ± 0.002 | 0.965 ± 0.003 | 0.836 | 0.394 | 0.459 | 0 / 16 | 989 |
| 1 | 2 season(s) | 1.5 | Location-free | 0.564 ± 0.004 | 0.980 ± 0.005 | 0.829 | 0.392 | 0.471 | 8 / 16 | 965 |
| 1 | 2 season(s) | 1.5 | Persistence | 0.563 ± 0.002 | 0.965 ± 0.003 | 0.836 | 0.394 | 0.459 | 0 / 16 | 989 |
| 1 | 3 season(s) | 1.5 | Location-free | 0.789 ± 0.006 | 0.619 ± 0.019 | 0.947 | 0.744 | 0.678 | 57 / 215 | 91 |
| 1 | 3 season(s) | 1.5 | Persistence | 0.756 ± 0.006 | 0.514 ± 0.017 | 0.944 | 0.715 | 0.61 | 0 / 215 | 75 |
| 1 | full | 1.5 | Location-free | 0.799 ± 0.007 | 0.761 ± 0.022 | 0.946 | 0.734 | 0.718 | 49 / 144 | 158 |
| 1 | full | 1.5 | Persistence | 0.774 ± 0.004 | 0.673 ± 0.009 | 0.944 | 0.704 | 0.673 | 0 / 144 | 144 |
| 2 | 1 season(s) | 1.5 | Location-free | 0.572 ± 0.004 | 0.950 ± 0.010 | 0.835 | 0.414 | 0.467 | 43 / 62 | 936 |
| 2 | 1 season(s) | 1.5 | Persistence | 0.540 ± 0.004 | 0.859 ± 0.008 | 0.828 | 0.383 | 0.409 | 0 / 62 | 1036 |
| 2 | 2 season(s) | 1.5 | Location-free | 0.572 ± 0.004 | 0.950 ± 0.010 | 0.835 | 0.414 | 0.467 | 43 / 62 | 936 |
| 2 | 2 season(s) | 1.5 | Persistence | 0.540 ± 0.004 | 0.859 ± 0.008 | 0.828 | 0.383 | 0.409 | 0 / 62 | 1036 |
| 2 | 3 season(s) | 1.5 | Location-free | 0.745 ± 0.004 | 0.584 ± 0.009 | 0.939 | 0.702 | 0.593 | 99 / 270 | 171 |
| 2 | 3 season(s) | 1.5 | Persistence | 0.674 ± 0.007 | 0.389 ± 0.016 | 0.926 | 0.633 | 0.462 | 0 / 270 | 131 |
| 2 | full | 1.5 | Location-free | 0.746 ± 0.005 | 0.692 ± 0.011 | 0.939 | 0.684 | 0.614 | 93 / 219 | 248 |
| 2 | full | 1.5 | Persistence | 0.680 ± 0.005 | 0.505 ± 0.009 | 0.926 | 0.609 | 0.505 | 0 / 219 | 219 |
