"""Earliest allowed date for research inputs."""

MIN_YEAR = 2020
MIN_DAY = MIN_YEAR * 10000 + 101


def validate_years(years):
    if any(year < MIN_YEAR for year in years):
        raise ValueError(f'research inputs must be from {MIN_YEAR} onward')


def validate_days(dates):
    if len(dates) and min(dates) < MIN_DAY:
        raise ValueError(f'research inputs must be on or after {MIN_DAY}')
