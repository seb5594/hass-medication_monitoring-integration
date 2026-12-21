"""Dose slots, dose windows and adherence streaks.

Everything in here is plain Python without Home Assistant imports, so the
rules that decide "taken", "missed" and "streak" stay easy to read and can be
unit tested on their own.

Vocabulary used throughout the integration:

* A *slot* is one scheduled dose, e.g. "2026-12-21 08:00".
* The *dose window* is how long a slot may stay open before it counts as
  missed. It never reaches past the next slot of the same medication, so at
  most one slot is open at a time and a late dose is never confused with the
  following one.
* A *streak* counts the calendar days since the first taken dose after the
  most recent missed one. Skipped doses are a deliberate decision and neither
  extend nor break it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable

SLOT_TAKEN = "taken"
SLOT_SKIPPED = "skipped"
SLOT_MISSED = "missed"
SLOT_OPEN = "open"
SLOT_UPCOMING = "upcoming"

ACTION_TAKEN = "taken"
ACTION_SKIPPED = "skipped"

DEFAULT_DOSE_WINDOW_HOURS = 24
# A dose taken this long before its slot still counts for that slot.
EARLY_DOSE_ALLOWANCE = timedelta(hours=2)
# How far ahead to look for the next dose of a medication with a long interval.
MAX_LOOKAHEAD_DAYS = 400

_SLOT_KEY_FORMAT = "%Y-%m-%dT%H:%M"


def slot_key(moment: datetime) -> str:
    """Return the stable, timezone-free identifier of a slot."""
    return moment.strftime(_SLOT_KEY_FORMAT)


def parse_slot_key(key: str, tzinfo: Any) -> datetime | None:
    """Turn a slot key back into an aware datetime, or None when malformed."""
    try:
        return datetime.strptime(key, _SLOT_KEY_FORMAT).replace(tzinfo=tzinfo)
    except (TypeError, ValueError):
        return None


def _parse_times(raw: Iterable[str]) -> tuple[time, ...]:
    parsed: set[time] = set()
    for value in raw:
        try:
            parsed.add(time.fromisoformat(value))
        except (TypeError, ValueError):
            continue
    return tuple(sorted(parsed))


def _parse_date(raw: Any) -> date | None:
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10])
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Schedule:
    """When a scheduled medication is due."""

    times: tuple[time, ...]
    weekdays: frozenset[int]
    interval_days: int
    start_date: date | None
    window: timedelta

    @classmethod
    def from_medication(cls, med: dict[str, Any]) -> Schedule:
        """Build the schedule from a stored medication."""
        interval = max(1, int(med.get("interval_days") or 1))
        window_hours = float(med.get("dose_window_hours") or DEFAULT_DOSE_WINDOW_HOURS)
        return cls(
            times=_parse_times(med.get("times", [])),
            weekdays=frozenset(med.get("days", [])),
            interval_days=interval,
            start_date=_parse_date(med.get("start_date")),
            window=timedelta(hours=max(window_hours, 0.25)),
        )

    def occurs_on(self, day: date) -> bool:
        """Return True when doses are scheduled on the given day."""
        if self.start_date is not None and day < self.start_date:
            return False
        if self.interval_days > 1:
            anchor = self.start_date or day
            return (day - anchor).days % self.interval_days == 0
        return not self.weekdays or day.weekday() in self.weekdays

    def slots_between(self, start: datetime, end: datetime) -> list[datetime]:
        """Return all slots with start <= slot < end, oldest first."""
        if not self.times or end <= start:
            return []
        slots: list[datetime] = []
        day = start.date()
        while day <= end.date():
            if self.occurs_on(day):
                for dose_time in self.times:
                    moment = datetime.combine(day, dose_time, tzinfo=start.tzinfo)
                    if start <= moment < end:
                        slots.append(moment)
            day += timedelta(days=1)
        return slots

    def next_slot_after(self, moment: datetime) -> datetime | None:
        """Return the first slot strictly after the given moment."""
        if not self.times:
            return None
        day = moment.date()
        for _ in range(MAX_LOOKAHEAD_DAYS):
            if self.occurs_on(day):
                for dose_time in self.times:
                    candidate = datetime.combine(day, dose_time, tzinfo=moment.tzinfo)
                    if candidate > moment:
                        return candidate
            day += timedelta(days=1)
        return None

    def window_end(self, scheduled: datetime, following: datetime | None) -> datetime:
        """Return when a slot stops accepting its dose."""
        end = scheduled + self.window
        if following is not None and following < end:
            return following
        return end


@dataclass
class DoseSlot:
    """One scheduled dose and what happened to it."""

    key: str
    scheduled: datetime
    window_end: datetime
    status: str
    handled_at: str | None = None

    @property
    def is_final(self) -> bool:
        """Return True when the slot can no longer change by itself."""
        return self.status in (SLOT_TAKEN, SLOT_SKIPPED, SLOT_MISSED)


def entry_slot_key(entry: dict[str, Any]) -> str | None:
    """Return the slot a log entry belongs to, including pre-window entries."""
    if entry.get("slot"):
        return entry["slot"]
    if entry.get("date") and entry.get("scheduled_time"):
        return f"{entry['date']}T{entry['scheduled_time']}"
    return None


def _parse_timestamp(raw: Any, tzinfo: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(raw))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=tzinfo)


def build_slots(
    schedule: Schedule,
    log: list[dict[str, Any]],
    start: datetime,
    now: datetime,
) -> list[DoseSlot]:
    """Return every slot from start up to the next upcoming one, with status.

    Log entries that name their slot are matched directly. Entries written
    by older versions without a slot are assigned to the oldest unhandled
    slot whose window contains the time they were logged.
    """
    moments = schedule.slots_between(start, now + timedelta(seconds=1))
    upcoming = schedule.next_slot_after(now)
    if upcoming is not None:
        moments.append(upcoming)
    if not moments:
        return []

    following = schedule.next_slot_after(moments[-1])
    slots: list[DoseSlot] = []
    for index, moment in enumerate(moments):
        nxt = moments[index + 1] if index + 1 < len(moments) else following
        slots.append(
            DoseSlot(
                key=slot_key(moment),
                scheduled=moment,
                window_end=schedule.window_end(moment, nxt),
                status=SLOT_UPCOMING,
            )
        )

    by_key = {slot.key: slot for slot in slots}
    unassigned: list[tuple[datetime, str, str | None]] = []
    for entry in log:
        action = entry.get("action")
        if action not in (ACTION_TAKEN, ACTION_SKIPPED):
            continue
        key = entry_slot_key(entry)
        if key is not None:
            if key in by_key:
                by_key[key].status = action
                by_key[key].handled_at = entry.get("taken_at")
            continue
        logged_at = _parse_timestamp(entry.get("taken_at"), now.tzinfo)
        if action == ACTION_TAKEN and logged_at is not None:
            unassigned.append((logged_at, action, entry.get("taken_at")))

    for logged_at, action, raw in sorted(unassigned):
        for slot in slots:
            if slot.status != SLOT_UPCOMING:
                continue
            if slot.scheduled - EARLY_DOSE_ALLOWANCE <= logged_at < slot.window_end:
                slot.status = action
                slot.handled_at = raw
                break

    for slot in slots:
        if slot.status != SLOT_UPCOMING:
            continue
        if now >= slot.window_end:
            slot.status = SLOT_MISSED
        elif slot.scheduled <= now:
            slot.status = SLOT_OPEN
    return slots


def open_slot(slots: list[DoseSlot]) -> DoseSlot | None:
    """Return the slot that is waiting for its dose right now."""
    return next((slot for slot in slots if slot.status == SLOT_OPEN), None)


def next_upcoming_slot(slots: list[DoseSlot]) -> DoseSlot | None:
    """Return the next slot that has not started yet."""
    return next((slot for slot in slots if slot.status == SLOT_UPCOMING), None)


def resolve_target_slot(
    slots: list[DoseSlot],
    now: datetime,
    requested_key: str | None = None,
    requested_time: str | None = None,
) -> DoseSlot | None:
    """Pick the slot a "taken" or "skipped" action applies to.

    An explicit slot key wins. A bare HH:MM picks the latest slot at that
    time which is not in the future beyond the early allowance. Without any
    hint the open slot is used, or the next one when it is close enough.
    """
    if requested_key:
        return next((slot for slot in slots if slot.key == requested_key), None)

    latest_start = now + EARLY_DOSE_ALLOWANCE
    if requested_time:
        candidates = [
            slot
            for slot in slots
            if slot.key.endswith(f"T{requested_time}") and slot.scheduled <= latest_start
        ]
        return candidates[-1] if candidates else None

    current = open_slot(slots)
    if current is not None:
        return current
    upcoming = next_upcoming_slot(slots)
    if upcoming is not None and upcoming.scheduled <= latest_start:
        return upcoming
    return None


@dataclass(frozen=True)
class Adherence:
    """How well a medication has been taken recently."""

    streak_days: int
    streak_since: datetime | None
    last_missed: datetime | None
    taken_recent: int
    missed_recent: int

    @property
    def adherence_percent(self) -> int | None:
        """Return the share of decided doses that were taken, if any."""
        total = self.taken_recent + self.missed_recent
        if total == 0:
            return None
        return round(self.taken_recent * 100 / total)


def evaluate_adherence(
    slots: list[DoseSlot],
    now: datetime,
    carried_since: datetime | None,
    recent: timedelta = timedelta(days=30),
) -> Adherence:
    """Derive the streak and recent adherence from evaluated slots.

    `carried_since` is the streak start remembered from earlier runs. It
    keeps long streaks alive after old log entries have been pruned.
    """
    missed = [slot for slot in slots if slot.status == SLOT_MISSED]
    taken = [slot for slot in slots if slot.status == SLOT_TAKEN]
    last_missed = missed[-1] if missed else None

    if last_missed is not None:
        after_miss = [slot for slot in taken if slot.scheduled > last_missed.scheduled]
        since = after_miss[0].scheduled if after_miss else None
    else:
        candidates = [moment for moment in (carried_since,) if moment is not None]
        if taken:
            candidates.append(taken[0].scheduled)
        since = min(candidates) if candidates else None

    streak_days = (now.date() - since.date()).days + 1 if since is not None else 0
    recent_start = now - recent
    return Adherence(
        streak_days=max(streak_days, 0),
        streak_since=since,
        last_missed=last_missed.scheduled if last_missed else None,
        taken_recent=sum(1 for slot in taken if slot.scheduled >= recent_start),
        missed_recent=sum(1 for slot in missed if slot.scheduled >= recent_start),
    )


def next_transition(slots: list[DoseSlot], now: datetime) -> datetime | None:
    """Return the next moment at which any slot status changes by itself."""
    moments: list[datetime] = []
    for slot in slots:
        if slot.status == SLOT_UPCOMING:
            moments.append(slot.scheduled)
        elif slot.status == SLOT_OPEN:
            moments.append(slot.window_end)
    future = [moment for moment in moments if moment > now]
    return min(future) if future else None


def legacy_streak_start(log: list[dict[str, Any]], today: date) -> date | None:
    """Return where the calendar-day streak of older versions started.

    Older versions counted consecutive days with a taken dose, ending today.
    Yesterday is accepted too, because today's dose may simply not be due yet.
    """
    taken_days = {
        day
        for day in (_parse_date(e.get("date")) for e in log if e.get("action") == ACTION_TAKEN)
        if day is not None
    }
    cursor = today if today in taken_days else today - timedelta(days=1)
    if cursor not in taken_days:
        return None
    while cursor - timedelta(days=1) in taken_days:
        cursor -= timedelta(days=1)
    return cursor
