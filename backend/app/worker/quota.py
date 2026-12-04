import math

DAILY_LIMIT = 10_000
_UNITS_PER_POLL = 101  # search.list = 100, videos.list = 1


def projected_units(n_keywords: int, interval_min: int) -> int:
    """Projected daily YouTube API quota units for the given polling setup."""
    return n_keywords * math.ceil(1440 / interval_min) * _UNITS_PER_POLL
