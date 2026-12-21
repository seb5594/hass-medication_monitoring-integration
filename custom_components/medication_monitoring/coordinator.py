"""DataUpdateCoordinator for Medication Monitoring."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any
import uuid

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
import homeassistant.util.dt as dt_util

from .const import (
    ADHERENCE_RECENT_DAYS,
    CONF_CURRENT_STOCK,
    CONF_DOSE_WINDOW_HOURS,
    CONF_INTERVAL_DAYS,
    CONF_MED_PRIORITY,
    CONF_NOTIF_OVERDUE_REPEAT_MINUTES,
    CONF_NOTIFICATIONS,
    CONF_PERSON_CAREGIVER_TARGETS,
    CONF_PERSON_ENTITY,
    CONF_PERSON_ESCALATION,
    CONF_PERSON_ID,
    CONF_PERSON_NAME,
    CONF_PERSON_NOTIFY_TARGETS,
    CONF_PERSONS,
    CONF_START_DATE,
    CONF_STOCK_LOW_THRESHOLD,
    CONF_STOCK_PER_DOSE,
    CONF_STOCK_TRACKING_ENABLED,
    DATA_SCHEMA,
    DEFAULT_AS_NEEDED_MAX_PER_24H,
    DEFAULT_AS_NEEDED_MAX_PER_DAY,
    DEFAULT_AS_NEEDED_MIN_HOURS,
    DEFAULT_INTERVAL_DAYS,
    DEFAULT_OVERDUE_REPEAT_MINUTES,
    DEFAULT_STOCK_LOW_THRESHOLD,
    DEFAULT_STOCK_PER_DOSE,
    DOMAIN,
    DUE_SOON_MINUTES,
    LOG_RETENTION_DAYS,
    MED_TYPE_AS_NEEDED,
    MED_TYPE_SCHEDULED,
    STORAGE_KEY,
    STORAGE_VERSION,
    STREAK_SINCE,
    TRACKING_SINCE,
)
from .escalation import PRIORITY_NORMAL, PROFILE_STANDARD
from .legacy import async_load_legacy_data
from .migration import migrate_data
from .schedule import (
    ACTION_SKIPPED,
    ACTION_TAKEN,
    DEFAULT_DOSE_WINDOW_HOURS,
    EARLY_DOSE_ALLOWANCE,
    SLOT_MISSED,
    SLOT_OPEN,
    SLOT_UPCOMING,
    DoseSlot,
    Schedule,
    build_slots,
    evaluate_adherence,
    legacy_streak_start,
    next_transition,
    next_upcoming_slot,
    open_slot,
    resolve_target_slot,
)

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = timedelta(minutes=1)

# Stored medication fields with their defaults. Shared by "add" and "update"
# so every field is handled in exactly one place.
_MEDICATION_FIELDS: dict[str, Any] = {
    "name": "",
    "dose": "",
    "med_type": MED_TYPE_SCHEDULED,
    "times": [],
    "days": [],
    "notes": "",
    CONF_PERSON_ID: None,
    CONF_MED_PRIORITY: PRIORITY_NORMAL,
    CONF_DOSE_WINDOW_HOURS: DEFAULT_DOSE_WINDOW_HOURS,
    CONF_INTERVAL_DAYS: DEFAULT_INTERVAL_DAYS,
    CONF_START_DATE: None,
    "as_needed_max_per_day": DEFAULT_AS_NEEDED_MAX_PER_DAY,
    "as_needed_max_per_24h": DEFAULT_AS_NEEDED_MAX_PER_24H,
    "as_needed_min_hours": DEFAULT_AS_NEEDED_MIN_HOURS,
    CONF_STOCK_TRACKING_ENABLED: False,
    CONF_CURRENT_STOCK: None,
    CONF_STOCK_PER_DOSE: DEFAULT_STOCK_PER_DOSE,
    CONF_STOCK_LOW_THRESHOLD: DEFAULT_STOCK_LOW_THRESHOLD,
    "notification_overrides": {},
}

# Changing any of these invalidates how past slots line up with the log.
_SCHEDULE_FIELDS = ("times", "days", CONF_INTERVAL_DAYS, CONF_START_DATE, "med_type")

_PERSON_FIELDS: dict[str, Any] = {
    CONF_PERSON_NAME: "",
    CONF_PERSON_ENTITY: None,
    CONF_PERSON_NOTIFY_TARGETS: [],
    CONF_PERSON_CAREGIVER_TARGETS: [],
    CONF_PERSON_ESCALATION: PROFILE_STANDARD,
}


@dataclass
class _SlotCache:
    """Evaluated slots of one medication, valid until the next status change."""

    revision: int
    valid_until: datetime | None
    slots: list[DoseSlot]


class MedicationCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Manage medications, persons and the dose log."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.entry_id = entry_id
        self._store: Store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry_id}")
        self._persons: list[dict[str, Any]] = []
        self._medications: list[dict[str, Any]] = []
        self._dose_log: dict[str, list[dict[str, Any]]] = {}
        self._notification_config: dict[str, Any] = {}
        # Bumped on every change, so cached slot evaluations know they are stale.
        self._revision = 0
        self._slot_cache: dict[str, _SlotCache] = {}
        # Notifier is set by __init__.py after construction
        self._notifier: Any = None
        self._shutdown_requested = False

    def _schedule_refresh(self) -> None:
        """Schedule refreshes unless the coordinator is being unloaded."""
        if self._shutdown_requested:
            return
        super()._schedule_refresh()

    def shutdown(self) -> None:
        """Stop refreshes synchronously for old Core unload callbacks."""
        # Older Core versions can finish a refresh after unload starts. Keep
        # listeners intact for the entity teardown, but prevent that refresh
        # from scheduling a new timer.
        self._shutdown_requested = True
        unschedule_refresh = getattr(self, "_unschedule_refresh", None)
        if unschedule_refresh is not None:
            unschedule_refresh()
        request_refresh_task = getattr(self, "_request_refresh_task", None)
        if request_refresh_task is not None:
            request_refresh_task.cancel()
            self._request_refresh_task = None

    async def async_shutdown(self) -> None:
        """Stop refreshes on every supported Home Assistant release."""
        self.shutdown()

        parent_shutdown = getattr(super(), "async_shutdown", None)
        if parent_shutdown is not None:
            await parent_shutdown()

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    async def async_load(self, legacy_entry_id: str | None = None) -> None:
        """Load our data and import the legacy store on first setup only."""
        stored = await self._store.async_load()
        if stored is None and legacy_entry_id is not None:
            stored = await async_load_legacy_data(self.hass, legacy_entry_id)
            if stored is None:
                raise ConfigEntryNotReady("The legacy tracker must be stopped and have readable data")

        stored = stored or {"schema": DATA_SCHEMA}
        needs_save = stored.get("schema", 1) < DATA_SCHEMA
        stored = migrate_data(stored, dt_util.now())

        self._persons = stored.get(CONF_PERSONS, [])
        self._medications = stored.get("medications", [])
        self._dose_log = _pruned_log(stored.get("dose_log", {}), dt_util.now())
        self._notification_config = stored.get(CONF_NOTIFICATIONS, {})
        if needs_save:
            await self._async_save()
        await self._async_cleanup_orphaned_devices()

    async def _async_cleanup_orphaned_devices(self) -> None:
        """Remove devices that no longer have a corresponding medication."""
        device_registry = dr.async_get(self.hass)
        valid_device_ids = {f"{self.entry_id}_{med['id']}" for med in self._medications}
        for dev in dr.async_entries_for_config_entry(device_registry, self.entry_id):
            dev_med_ids = {ident[1] for ident in dev.identifiers if ident[0] == DOMAIN}
            if not any(d in valid_device_ids for d in dev_med_ids):
                _LOGGER.debug("Removing orphaned device %s", dev.name)
                device_registry.async_remove_device(dev.id)

    async def _async_update_data(self) -> dict[str, Any]:
        """Recalculate derived state for all medications, then check notifications."""
        now = dt_util.now()
        result = {med["id"]: self._build_med_state(med, now) for med in self._medications}

        if self._remember_streaks(result):
            await self._async_save()

        if self._notifier is not None:
            try:
                await self._notifier.async_check_and_notify(result)
            except Exception as err:  # noqa: BLE001 - a failed push must not stop updates
                _LOGGER.error("Notification check failed: %s", err)

        return result

    def _remember_streaks(self, states: dict[str, dict[str, Any]]) -> bool:
        """Store streak starts so they survive pruning of old log entries."""
        changed = False
        for index, med in enumerate(self._medications):
            if med.get("med_type") == MED_TYPE_AS_NEEDED:
                continue
            since = states.get(med["id"], {}).get(STREAK_SINCE)
            if med.get(STREAK_SINCE) != since:
                self._medications[index] = {**med, STREAK_SINCE: since}
                changed = True
        return changed

    # ------------------------------------------------------------------
    # Public accessors
    # ------------------------------------------------------------------

    @property
    def medications(self) -> list[dict[str, Any]]:
        return list(self._medications)

    @property
    def persons(self) -> list[dict[str, Any]]:
        return list(self._persons)

    @property
    def notification_config(self) -> dict[str, Any]:
        return dict(self._notification_config)

    def get_medication(self, med_id: str) -> dict[str, Any] | None:
        return next((m for m in self._medications if m["id"] == med_id), None)

    def get_person(self, person_id: str | None) -> dict[str, Any] | None:
        if not person_id:
            return None
        return next((p for p in self._persons if p["id"] == person_id), None)

    def person_for(self, med: dict[str, Any]) -> dict[str, Any] | None:
        """Return the person a medication belongs to, if any."""
        return self.get_person(med.get(CONF_PERSON_ID))

    def get_med_state(self, med_id: str) -> dict[str, Any]:
        if self.data and med_id in self.data:
            return self.data[med_id]
        med = self.get_medication(med_id)
        if med:
            return self._build_med_state(med, dt_util.now())
        return {}

    # ------------------------------------------------------------------
    # Persons
    # ------------------------------------------------------------------

    async def async_add_person(self, config: dict[str, Any]) -> str:
        person_id = str(uuid.uuid4())
        self._persons.append({"id": person_id, **_merge_fields(_PERSON_FIELDS, config)})
        await self._async_save()
        await self.async_refresh()
        return person_id

    async def async_update_person(self, person_id: str, config: dict[str, Any]) -> bool:
        for index, person in enumerate(self._persons):
            if person["id"] == person_id:
                self._persons[index] = {
                    "id": person_id,
                    **_merge_fields(_PERSON_FIELDS, config, person),
                }
                await self._async_save()
                await self.async_refresh()
                return True
        return False

    async def async_remove_person(self, person_id: str) -> bool:
        """Remove a person; their medications stay and become unassigned."""
        if self.get_person(person_id) is None:
            return False
        self._persons = [p for p in self._persons if p["id"] != person_id]
        self._medications = [
            {**med, CONF_PERSON_ID: None} if med.get(CONF_PERSON_ID) == person_id else med
            for med in self._medications
        ]
        await self._async_save()
        await self.async_refresh()
        return True

    # ------------------------------------------------------------------
    # Medication CRUD
    # ------------------------------------------------------------------

    async def async_add_medication(self, config: dict[str, Any]) -> str:
        med_id = str(uuid.uuid4())
        self._medications.append(
            {
                "id": med_id,
                **_merge_fields(_MEDICATION_FIELDS, config),
                TRACKING_SINCE: dt_util.now().isoformat(),
                STREAK_SINCE: None,
            }
        )
        await self._async_save()
        await self.async_refresh()
        return med_id

    async def async_update_medication(self, med_id: str, config: dict[str, Any]) -> bool:
        for index, med in enumerate(self._medications):
            if med["id"] != med_id:
                continue
            updated = {**med, **_merge_fields(_MEDICATION_FIELDS, config, med)}
            if any(updated.get(key) != med.get(key) for key in _SCHEDULE_FIELDS):
                # Old log entries no longer line up with the new schedule.
                # Judge only slots from now on and carry the streak over.
                updated[TRACKING_SINCE] = dt_util.now().isoformat()
                updated[STREAK_SINCE] = self.get_med_state(med_id).get(STREAK_SINCE)
            self._medications[index] = updated
            await self._async_save()
            await self.async_refresh()
            return True
        return False

    async def async_remove_medication(self, med_id: str) -> bool:
        before = len(self._medications)
        self._medications = [m for m in self._medications if m["id"] != med_id]
        if len(self._medications) == before:
            return False

        self._dose_log.pop(med_id, None)
        self._slot_cache.pop(med_id, None)
        await self._async_save()

        entity_registry = er.async_get(self.hass)
        for entry in er.async_entries_for_config_entry(entity_registry, self.entry_id):
            if entry.unique_id.startswith(f"{self.entry_id}_{med_id}_"):
                entity_registry.async_remove(entry.entity_id)

        device_registry = dr.async_get(self.hass)
        device = device_registry.async_get_device(
            identifiers={(DOMAIN, f"{self.entry_id}_{med_id}")}
        )
        if device:
            device_registry.async_remove_device(device.id)
        await self.async_refresh()
        return True

    # ------------------------------------------------------------------
    # Notification config
    # ------------------------------------------------------------------

    async def async_update_notification_config(self, config: dict[str, Any]) -> None:
        """Persist global notification settings."""
        self._notification_config = config
        await self._async_save()

    async def async_update_med_notification_overrides(
        self, med_id: str, overrides: dict[str, Any]
    ) -> bool:
        """Persist per-medication notification overrides."""
        if not self._set_med_field(med_id, "notification_overrides", overrides):
            return False
        await self._async_save()
        return True

    # ------------------------------------------------------------------
    # Dose logging
    # ------------------------------------------------------------------

    async def async_mark_taken(
        self,
        med_id: str,
        taken_at: datetime | None = None,
        scheduled_time: str | None = None,
        slot: str | None = None,
    ) -> bool:
        med = self.get_medication(med_id)
        if not med:
            return False
        moment = taken_at or dt_util.now()
        target = self._resolve_slot(med, moment, slot, scheduled_time)
        self._append_log(med_id, ACTION_TAKEN, moment, target)

        if med.get(CONF_STOCK_TRACKING_ENABLED) and med.get(CONF_CURRENT_STOCK) is not None:
            per_dose = med.get(CONF_STOCK_PER_DOSE, DEFAULT_STOCK_PER_DOSE)
            self._set_med_field(
                med_id,
                CONF_CURRENT_STOCK,
                max(0.0, round(med[CONF_CURRENT_STOCK] - per_dose, 2)),
            )

        await self._async_save()
        await self.async_refresh()

        if self._notifier is not None:
            try:
                await self._notifier.async_notify_taken(med_id)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("Taken notification failed: %s", err)
        return True

    async def async_mark_skipped(
        self,
        med_id: str,
        scheduled_time: str | None = None,
        slot: str | None = None,
    ) -> bool:
        med = self.get_medication(med_id)
        if not med:
            return False
        moment = dt_util.now()
        target = self._resolve_slot(med, moment, slot, scheduled_time)
        self._append_log(med_id, ACTION_SKIPPED, moment, target)
        await self._async_save()
        await self.async_refresh()

        if self._notifier is not None:
            try:
                await self._notifier.async_notify_skipped(med_id)
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("Skipped notification cleanup failed: %s", err)
        return True

    async def async_reset_today(self, med_id: str) -> bool:
        if not self.get_medication(med_id):
            return False
        today = dt_util.now().date().isoformat()
        self._dose_log[med_id] = [
            e for e in self._dose_log.get(med_id, []) if e.get("date") != today
        ]
        await self._async_save()
        await self.async_refresh()
        return True

    async def async_notify_caregivers(self, med_id: str, message: str | None = None) -> bool:
        """Tell the caregivers of a medication's person right now."""
        med = self.get_medication(med_id)
        if not med or self._notifier is None:
            return False
        return await self._notifier.async_alert_caregivers_now(med, message)

    async def async_adjust_stock(self, med_id: str, amount: float) -> bool:
        """Add to (or subtract from) a medication's current stock level."""
        med = self.get_medication(med_id)
        if not med or not med.get(CONF_STOCK_TRACKING_ENABLED):
            return False
        current = med.get(CONF_CURRENT_STOCK) or 0
        return await self._async_write_stock(med_id, current + amount)

    async def async_set_stock(self, med_id: str, value: float) -> bool:
        """Set a medication's current stock to an absolute value."""
        med = self.get_medication(med_id)
        if not med or not med.get(CONF_STOCK_TRACKING_ENABLED):
            return False
        return await self._async_write_stock(med_id, value)

    async def _async_write_stock(self, med_id: str, new_value: float) -> bool:
        if not self._set_med_field(med_id, CONF_CURRENT_STOCK, max(0.0, round(new_value, 2))):
            return False
        await self._async_save()
        await self.async_refresh()
        return True

    def _set_med_field(self, med_id: str, key: str, value: Any) -> bool:
        for index, med in enumerate(self._medications):
            if med["id"] == med_id:
                self._medications[index] = {**med, key: value}
                return True
        return False

    def _append_log(
        self, med_id: str, action: str, moment: datetime, target: DoseSlot | None
    ) -> None:
        self._dose_log.setdefault(med_id, []).append(
            {
                "date": dt_util.as_local(moment).date().isoformat(),
                "taken_at": moment.isoformat(),
                # scheduled_time keeps the log readable for older releases.
                "scheduled_time": target.scheduled.strftime("%H:%M") if target else None,
                "slot": target.key if target else None,
                "action": action,
            }
        )

    def _resolve_slot(
        self,
        med: dict[str, Any],
        moment: datetime,
        requested_key: str | None,
        requested_time: str | None,
    ) -> DoseSlot | None:
        """Find the slot a logged action belongs to (None for extra doses)."""
        if med.get("med_type") == MED_TYPE_AS_NEEDED:
            return None
        now = dt_util.now()
        slots = self._slots_for(med, now)
        if requested_key or requested_time:
            return resolve_target_slot(slots, now, requested_key, requested_time)
        if moment < now - timedelta(minutes=1):
            # Back-dated entry: use the slot whose window contained that moment.
            return next(
                (
                    slot
                    for slot in slots
                    if slot.status in (SLOT_OPEN, SLOT_MISSED, SLOT_UPCOMING)
                    and slot.scheduled - EARLY_DOSE_ALLOWANCE <= moment < slot.window_end
                ),
                None,
            )
        return resolve_target_slot(slots, now)

    # ------------------------------------------------------------------
    # Internal state calculation
    # ------------------------------------------------------------------

    def _slots_for(self, med: dict[str, Any], now: datetime) -> list[DoseSlot]:
        """Return evaluated slots, recomputed only when something changed."""
        cached = self._slot_cache.get(med["id"])
        if (
            cached is not None
            and cached.revision == self._revision
            and (cached.valid_until is None or now < cached.valid_until)
        ):
            return cached.slots

        horizon = now - timedelta(days=LOG_RETENTION_DAYS)
        tracking_since = _parse_iso(med.get(TRACKING_SINCE)) or horizon
        slots = build_slots(
            Schedule.from_medication(med),
            self._dose_log.get(med["id"], []),
            max(horizon, tracking_since),
            now,
        )
        self._slot_cache[med["id"]] = _SlotCache(
            self._revision, next_transition(slots, now), slots
        )
        return slots

    def _build_med_state(self, med: dict[str, Any], now: datetime) -> dict[str, Any]:
        person = self.person_for(med)
        common = {
            "name": med["name"],
            "dose": med.get("dose", ""),
            "notes": med.get("notes", ""),
            "med_type": med.get("med_type", MED_TYPE_SCHEDULED),
            CONF_PERSON_ID: person["id"] if person else None,
            "person_name": person[CONF_PERSON_NAME] if person else None,
            CONF_PERSON_ENTITY: person.get(CONF_PERSON_ENTITY) if person else None,
            CONF_MED_PRIORITY: med.get(CONF_MED_PRIORITY, PRIORITY_NORMAL),
            "last_taken": self._last_taken(med["id"]),
            **self._build_today_counts(med["id"], now),
            **self._build_stock_state(med),
        }
        if med.get("med_type") == MED_TYPE_AS_NEEDED:
            return {**common, **self._build_as_needed_state(med, now)}
        return {**common, **self._build_scheduled_state(med, now)}

    def _build_today_counts(self, med_id: str, now: datetime) -> dict[str, int]:
        today = now.date().isoformat()
        entries = [e for e in self._dose_log.get(med_id, []) if e.get("date") == today]
        return {
            "taken_today": sum(1 for e in entries if e.get("action") == ACTION_TAKEN),
            "skipped_today": sum(1 for e in entries if e.get("action") == ACTION_SKIPPED),
        }

    def _last_taken(self, med_id: str) -> str | None:
        return max(
            (
                e["taken_at"]
                for e in self._dose_log.get(med_id, [])
                if e.get("action") == ACTION_TAKEN and e.get("taken_at")
            ),
            default=None,
        )

    def _build_scheduled_state(self, med: dict[str, Any], now: datetime) -> dict[str, Any]:
        schedule = Schedule.from_medication(med)
        slots = self._slots_for(med, now)
        current = open_slot(slots)
        upcoming = next_upcoming_slot(slots)
        adherence = evaluate_adherence(
            slots,
            now,
            _parse_iso(med.get(STREAK_SINCE)),
            timedelta(days=ADHERENCE_RECENT_DAYS),
        )

        grace = timedelta(
            minutes=self._notification_config.get(
                CONF_NOTIF_OVERDUE_REPEAT_MINUTES, DEFAULT_OVERDUE_REPEAT_MINUTES
            )
        )
        is_due_now = current is not None and now < current.scheduled + grace
        is_overdue = current is not None and not is_due_now
        minutes_until_next = (
            (upcoming.scheduled - now).total_seconds() / 60 if upcoming else None
        )
        scheduled_today = schedule.occurs_on(now.date())

        return {
            "times": med.get("times", []),
            "days": med.get("days", []),
            CONF_INTERVAL_DAYS: schedule.interval_days,
            CONF_DOSE_WINDOW_HOURS: med.get(CONF_DOSE_WINDOW_HOURS, DEFAULT_DOSE_WINDOW_HOURS),
            "scheduled_today": scheduled_today,
            "doses_scheduled_today": len(schedule.times) if scheduled_today else 0,
            "open_slot": current.key if current else None,
            "open_since": current.scheduled.isoformat() if current else None,
            "window_ends_at": current.window_end.isoformat() if current else None,
            "is_due_now": is_due_now,
            "due_at_time": current.scheduled.isoformat() if is_due_now else None,
            "is_overdue": is_overdue,
            "overdue_since": current.scheduled.isoformat() if is_overdue else None,
            "is_due_soon": minutes_until_next is not None
            and 0 <= minutes_until_next <= DUE_SOON_MINUTES,
            "next_dose": upcoming.scheduled.isoformat() if upcoming else None,
            "next_dose_time": upcoming.scheduled.strftime("%H:%M") if upcoming else None,
            "next_slot": upcoming.key if upcoming else None,
            "streak": adherence.streak_days,
            STREAK_SINCE: adherence.streak_since.isoformat() if adherence.streak_since else None,
            "last_missed": adherence.last_missed.isoformat() if adherence.last_missed else None,
            "taken_recent": adherence.taken_recent,
            "missed_recent": adherence.missed_recent,
            "adherence_percent": adherence.adherence_percent,
            "missed_slots": [s.key for s in slots if s.status == SLOT_MISSED][-5:],
        }

    def _build_as_needed_state(self, med: dict[str, Any], now: datetime) -> dict[str, Any]:
        """Derive state for a PRN (as-needed) medication."""
        max_per_day: int = med.get("as_needed_max_per_day", DEFAULT_AS_NEEDED_MAX_PER_DAY)
        max_per_24h: int = med.get("as_needed_max_per_24h", DEFAULT_AS_NEEDED_MAX_PER_24H)
        min_hours: float = med.get("as_needed_min_hours", DEFAULT_AS_NEEDED_MIN_HOURS)

        taken_times = sorted(
            moment
            for moment in (
                _parse_iso(e.get("taken_at"))
                for e in self._dose_log.get(med["id"], [])
                if e.get("action") == ACTION_TAKEN
            )
            if moment is not None
        )
        taken_today = [t for t in taken_times if dt_util.as_local(t).date() == now.date()]
        taken_24h = [t for t in taken_times if t >= now - timedelta(hours=24)]

        is_available = True
        next_available: datetime | None = None
        if len(taken_today) >= max_per_day:
            is_available = False
        elif len(taken_24h) >= max_per_24h:
            is_available = False
            next_available = taken_24h[0] + timedelta(hours=24)
        elif taken_times and now < taken_times[-1] + timedelta(hours=min_hours):
            is_available = False
            next_available = taken_times[-1] + timedelta(hours=min_hours)

        return {
            "as_needed_max_per_day": max_per_day,
            "as_needed_max_per_24h": max_per_24h,
            "as_needed_min_hours": min_hours,
            "is_available": is_available,
            "next_available": next_available.isoformat() if next_available else None,
            "doses_taken_today": len(taken_today),
            "doses_taken_24h": len(taken_24h),
            # Scheduled fields do not apply to as-needed medications.
            "times": [],
            "days": [],
            "scheduled_today": False,
            "doses_scheduled_today": 0,
            "open_slot": None,
            "is_due_now": False,
            "is_overdue": False,
            "overdue_since": None,
            "is_due_soon": False,
            "next_dose": None,
            "next_dose_time": None,
            # As-needed doses have no window to miss: count days with a dose.
            "streak": _calendar_streak(self._dose_log.get(med["id"], []), now),
        }

    def _build_stock_state(self, med: dict[str, Any]) -> dict[str, Any]:
        """Derive stock-tracking fields shared by scheduled and as-needed medications."""
        tracking_enabled = bool(med.get(CONF_STOCK_TRACKING_ENABLED, False))
        current_stock = med.get(CONF_CURRENT_STOCK)
        stock_low_threshold = med.get(CONF_STOCK_LOW_THRESHOLD, DEFAULT_STOCK_LOW_THRESHOLD)
        return {
            "stock_tracking_enabled": tracking_enabled,
            "current_stock": current_stock,
            "stock_per_dose": med.get(CONF_STOCK_PER_DOSE, DEFAULT_STOCK_PER_DOSE),
            "stock_low_threshold": stock_low_threshold,
            "is_low_stock": tracking_enabled
            and current_stock is not None
            and current_stock <= stock_low_threshold,
        }

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    async def _async_save(self) -> None:
        self._revision += 1
        self._dose_log = _pruned_log(self._dose_log, dt_util.now())
        await self._store.async_save(
            {
                "schema": DATA_SCHEMA,
                CONF_PERSONS: self._persons,
                "medications": self._medications,
                "dose_log": self._dose_log,
                CONF_NOTIFICATIONS: self._notification_config,
            }
        )


# ----------------------------------------------------------------------
# Module-level helpers
# ----------------------------------------------------------------------


def _merge_fields(
    fields: dict[str, Any],
    config: dict[str, Any],
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Take each known field from config, then existing data, then the default."""
    existing = existing or {}
    return {key: config.get(key, existing.get(key, default)) for key, default in fields.items()}


def _pruned_log(
    log: dict[str, list[dict[str, Any]]], now: datetime
) -> dict[str, list[dict[str, Any]]]:
    cutoff = (now - timedelta(days=LOG_RETENTION_DAYS)).date().isoformat()
    return {
        med_id: [e for e in entries if e.get("date", "") >= cutoff]
        for med_id, entries in log.items()
    }


def _calendar_streak(log: list[dict[str, Any]], now: datetime) -> int:
    start = legacy_streak_start(log, now.date())
    return (now.date() - start).days + 1 if start else 0


def _parse_iso(raw: Any) -> datetime | None:
    if not raw:
        return None
    parsed = dt_util.parse_datetime(str(raw))
    if parsed is None:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
