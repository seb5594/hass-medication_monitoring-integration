"""Escalation rules for open doses.

Each person picks a profile that decides how hard reminders push: how often
they repeat, when they switch to a critical (Do-Not-Disturb bypassing) sound
and when family members are pulled in. Medication priority shortens the time
until a caregiver is told.

Like `schedule.py` this module has no Home Assistant imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

PRIORITY_NORMAL = "normal"
PRIORITY_IMPORTANT = "important"
PRIORITY_CRITICAL = "critical"
PRIORITIES = (PRIORITY_NORMAL, PRIORITY_IMPORTANT, PRIORITY_CRITICAL)

PROFILE_STANDARD = "standard"
PROFILE_PERSISTENT = "persistent"
PROFILE_RELENTLESS = "relentless"
PROFILES_ORDER = (PROFILE_STANDARD, PROFILE_PERSISTENT, PROFILE_RELENTLESS)


@dataclass(frozen=True)
class EscalationProfile:
    """How reminders for one person escalate while a dose stays open.

    `None` for the interval or the limit means "use the global notification
    settings", which keeps the behaviour of earlier versions for the
    standard profile.
    """

    key: str
    reminder_interval: timedelta | None
    max_reminders: int | None
    unlimited: bool
    critical_sound_from: int | None
    caregiver_delay: dict[str, timedelta | None] = field(default_factory=dict)


PROFILES: dict[str, EscalationProfile] = {
    PROFILE_STANDARD: EscalationProfile(
        key=PROFILE_STANDARD,
        reminder_interval=None,
        max_reminders=None,
        unlimited=False,
        critical_sound_from=None,
        caregiver_delay={
            PRIORITY_NORMAL: None,
            PRIORITY_IMPORTANT: timedelta(hours=2),
            PRIORITY_CRITICAL: timedelta(hours=1),
        },
    ),
    PROFILE_PERSISTENT: EscalationProfile(
        key=PROFILE_PERSISTENT,
        reminder_interval=timedelta(minutes=15),
        max_reminders=16,
        unlimited=False,
        critical_sound_from=3,
        caregiver_delay={
            PRIORITY_NORMAL: timedelta(hours=3),
            PRIORITY_IMPORTANT: timedelta(minutes=90),
            PRIORITY_CRITICAL: timedelta(minutes=45),
        },
    ),
    PROFILE_RELENTLESS: EscalationProfile(
        key=PROFILE_RELENTLESS,
        reminder_interval=timedelta(minutes=5),
        max_reminders=None,
        unlimited=True,
        critical_sound_from=1,
        caregiver_delay={
            PRIORITY_NORMAL: timedelta(hours=2),
            PRIORITY_IMPORTANT: timedelta(hours=1),
            PRIORITY_CRITICAL: timedelta(minutes=30),
        },
    ),
}


def get_profile(key: str | None) -> EscalationProfile:
    """Return a profile, falling back to the standard one for unknown keys."""
    return PROFILES.get(key or PROFILE_STANDARD, PROFILES[PROFILE_STANDARD])


def reminder_interval(profile: EscalationProfile, configured_minutes: int) -> timedelta:
    """Return the time between two overdue reminders."""
    return profile.reminder_interval or timedelta(minutes=configured_minutes)


def reminder_limit(profile: EscalationProfile, configured_max: int) -> int | None:
    """Return the maximum number of overdue reminders, or None for no limit."""
    if profile.unlimited:
        return None
    return profile.max_reminders or configured_max


def should_send_reminder(
    profile: EscalationProfile,
    sent: int,
    last_sent: datetime | None,
    now: datetime,
    configured_minutes: int,
    configured_max: int,
) -> bool:
    """Return True when the next overdue reminder is due."""
    limit = reminder_limit(profile, configured_max)
    if limit is not None and sent >= limit:
        return False
    if last_sent is None:
        return True
    return now - last_sent >= reminder_interval(profile, configured_minutes)


def uses_critical_sound(profile: EscalationProfile, priority: str, reminder_number: int) -> bool:
    """Return True when this reminder must break through silent mode.

    Life-critical medications always do. Otherwise the profile decides from
    which reminder on (1-based) the sound escalates.
    """
    if priority == PRIORITY_CRITICAL:
        return True
    threshold = profile.critical_sound_from
    return threshold is not None and reminder_number >= threshold


def caregiver_alert_due(
    profile: EscalationProfile,
    priority: str,
    scheduled: datetime,
    now: datetime,
) -> bool:
    """Return True when family members should hear about an open dose."""
    delay = profile.caregiver_delay.get(priority)
    return delay is not None and now - scheduled >= delay


def caregiver_notified_on_miss(priority: str) -> bool:
    """Return True when a missed dose of this priority is reported to family."""
    return priority in (PRIORITY_IMPORTANT, PRIORITY_CRITICAL)
