"""Bring stored data written by older versions up to the current layout.

Plain Python without Home Assistant imports. The migration only adds keys,
so a downgrade to an older release can still read the file.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .const import (
    CONF_DOSE_WINDOW_HOURS,
    CONF_INTERVAL_DAYS,
    CONF_MED_PRIORITY,
    CONF_PERSON_ID,
    CONF_PERSONS,
    DATA_SCHEMA,
    DEFAULT_INTERVAL_DAYS,
    STREAK_SINCE,
    TRACKING_SINCE,
)
from .escalation import PRIORITY_NORMAL
from .schedule import DEFAULT_DOSE_WINDOW_HOURS, legacy_streak_start


def migrate_data(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Return the data in the current layout, migrating older layouts."""
    if data.get("schema", 1) >= DATA_SCHEMA:
        return data

    dose_log = data.get("dose_log", {})
    medications = []
    for med in data.get("medications", []):
        migrated = {
            CONF_PERSON_ID: None,
            CONF_MED_PRIORITY: PRIORITY_NORMAL,
            CONF_DOSE_WINDOW_HOURS: DEFAULT_DOSE_WINDOW_HOURS,
            CONF_INTERVAL_DAYS: DEFAULT_INTERVAL_DAYS,
            **med,
        }
        # Earlier versions never recorded missed doses, so their log cannot
        # tell a forgotten dose from one that was never logged. Start the
        # window-based tracking now and keep the calendar streak people
        # already earned instead of judging the past retroactively.
        migrated.setdefault(TRACKING_SINCE, now.isoformat())
        if STREAK_SINCE not in migrated:
            start = legacy_streak_start(dose_log.get(med.get("id"), []), now.date())
            migrated[STREAK_SINCE] = (
                datetime.combine(start, datetime.min.time(), tzinfo=now.tzinfo).isoformat()
                if start
                else None
            )
        medications.append(migrated)

    return {
        **data,
        "schema": DATA_SCHEMA,
        CONF_PERSONS: data.get(CONF_PERSONS, []),
        "medications": medications,
    }
