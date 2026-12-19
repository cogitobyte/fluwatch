"""Epidemiological weeks (MMWR weeks, the calendar ILINet uses).

  - A week runs Sunday to Saturday.
  - Week 1 of a year is the first Sunday-to-Saturday week with at least 4 days in that year
    (equivalently: the week that contains 4 January).
  - Some years have 53 weeks.

A hospital uploads `week_start` dates; we map each date to the epiweek that contains it, then to the
flu season with the profile's rule (a season starts at week 40).
"""
from datetime import date, timedelta

import pandas as pd

from .profiles import FLU


def _week1_sunday(year):
    """The Sunday that starts week 1 of `year`: the Sunday on or before 4 January."""
    jan4 = date(year, 1, 4)
    return jan4 - timedelta(days=(jan4.weekday() + 1) % 7)       # Python: Monday=0 ... Sunday=6


def epiweek(d):
    """(epi year, epi week) of any calendar date."""
    d = pd.Timestamp(d).date()
    sunday = d - timedelta(days=(d.weekday() + 1) % 7)
    for year in (sunday.year + 1, sunday.year, sunday.year - 1):
        start = _week1_sunday(year)
        if sunday >= start:
            return year, (sunday - start).days // 7 + 1
    raise ValueError(d)


def week_start(year, week):
    """The Sunday that starts epi week `week` of epi year `year`."""
    return _week1_sunday(int(year)) + timedelta(weeks=int(week) - 1)


def season_of(year, week, profile=FLU):
    """'2023-24' for 2023 week 45, '2023-24' for 2024 week 10 (season starts at week 40)."""
    start = year if week >= profile.season_start_week else year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def week_of_season(year, week, profile=FLU):
    """0 for the season's first week (week 40), counting real calendar weeks (so gaps don't shift it)."""
    start_year = year if week >= profile.season_start_week else year - 1
    return (week_start(year, week) - week_start(start_year, profile.season_start_week)).days // 7
