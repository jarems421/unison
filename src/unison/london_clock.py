"""London wall-clock time, whatever the host's own time zone is (servers usually run on UTC).

British Summer Time runs from 01:00 UTC on the last Sunday of March to 01:00 UTC on the last Sunday of
October. Written out because the standard library has no time-zone data on Windows.
"""

from __future__ import annotations

import datetime as dt


def _last_sunday(year: int, month: int) -> dt.datetime:
    last = dt.datetime(year, month, 31, 1)
    return last - dt.timedelta(days=(last.weekday() + 1) % 7)


def london(timestamp: float) -> dt.datetime:
    """The wall clock in London at a Unix time, without a zone attached."""
    utc = dt.datetime(1970, 1, 1) + dt.timedelta(seconds=timestamp)
    summer = _last_sunday(utc.year, 3) <= utc < _last_sunday(utc.year, 10)
    return utc + dt.timedelta(hours=1 if summer else 0)


def timestamp(wall: dt.datetime) -> float:
    """The Unix time of a London wall clock. In the repeated autumn hour, the first of the two."""
    guess = (wall - dt.datetime(1970, 1, 1)).total_seconds()
    return guess - 3600 if london(guess - 3600) == wall else guess
