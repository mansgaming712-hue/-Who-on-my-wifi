"""When the monitor emails the audit report: ``[report] email = daily | weekly | monthly`` at ``hour`` (this computer's
local time), weekly on ``weekday``, monthly on the 1st. Standard library only.

The monitor already wakes up every scan cycle, so there's no separate timer: each cycle asks ``last_slot()`` for the
most recent scheduled time and sends once when that slot is newer than the last one sent (stored in the history
file, so it also works with ``monitor --once`` from cron). The first report goes out at the next scheduled time after
the schedule is switched on, never at once on start-up.
"""

from __future__ import annotations

import datetime as dt

EVERY = ("no", "daily", "weekly", "monthly")
DAYS = {"daily": 1, "weekly": 7, "monthly": 31}  # how far back each report looks (a month: the calendar month before)
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def last_slot(now: float, every: str, hour: int = 8, weekday: int = 0) -> float:
    """The most recent scheduled time at or before ``now`` (Unix time, local clock)."""
    t = dt.datetime.fromtimestamp(now)
    slot = t.replace(hour=hour, minute=0, second=0, microsecond=0)
    if every == "daily":
        if slot > t:
            slot -= dt.timedelta(days=1)
    elif every == "weekly":
        slot -= dt.timedelta(days=(slot.weekday() - weekday) % 7)
        if slot > t:
            slot -= dt.timedelta(days=7)
    elif every == "monthly":
        slot = slot.replace(day=1)
        if slot > t:
            prev = slot - dt.timedelta(days=1)
            slot = prev.replace(day=1)
    else:
        raise ValueError(f"unknown schedule {every!r}")
    return slot.timestamp()


def period(slot: float, every: str) -> tuple[float, float]:
    """(since, until) the report sent at ``slot`` covers: the day, week or calendar month before it."""
    if every == "monthly":
        end = dt.datetime.fromtimestamp(slot)
        start = (end - dt.timedelta(days=1)).replace(day=1, hour=end.hour, minute=0, second=0, microsecond=0)
        return start.timestamp(), slot
    return slot - DAYS[every] * 86400, slot
