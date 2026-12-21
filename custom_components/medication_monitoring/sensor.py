"""Sensor platform for Medication Monitoring."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
import homeassistant.util.dt as dt_util

from .compat import DeviceInfo, entity_name, get_coordinator
from .const import (
    ATTR_CURRENT_STOCK,
    ATTR_DOSE,
    ATTR_LAST_TAKEN,
    ATTR_NEXT_DOSE,
    ATTR_NOTES,
    ATTR_SCHEDULED_TIME,
    ATTR_SKIPPED_TODAY,
    ATTR_STREAK,
    ATTR_TAKEN_TODAY,
    ATTR_TIMES,
    DOMAIN,
    MED_TYPE_AS_NEEDED,
    SUFFIX_LAST_TAKEN,
    SUFFIX_NEXT_AVAILABLE,
    SUFFIX_NEXT_DOSE,
    SUFFIX_STOCK,
    SUFFIX_STREAK,
    SUFFIX_TAKEN_TODAY,
)
from .entity import medication_attributes
from .coordinator import MedicationCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor entities for each medication."""
    coordinator = get_coordinator(hass, entry)
    entities: list[SensorEntity] = []
    for med in coordinator.medications:
        entities += _sensors_for_med(coordinator, entry.entry_id, med["id"])
    async_add_entities(entities)

    # Dynamic addition when medications are added via options flow
    entry.async_on_unload(
        coordinator.async_add_listener(
            lambda: _async_update_entities(hass, coordinator, entry, async_add_entities)
        )
    )


_tracked_med_ids: dict[str, set[str]] = {}


def _async_update_entities(
    hass: HomeAssistant,
    coordinator: MedicationCoordinator,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add sensors for any newly added medications."""
    known = _tracked_med_ids.setdefault(entry.entry_id, set())
    new_entities: list[SensorEntity] = []
    for med in coordinator.medications:
        if med["id"] not in known:
            new_entities += _sensors_for_med(coordinator, entry.entry_id, med["id"])
    if new_entities:
        async_add_entities(new_entities)


def _sensors_for_med(
    coordinator: MedicationCoordinator, entry_id: str, med_id: str
) -> list[SensorEntity]:
    """Return all sensor entities for a single medication."""
    _tracked_med_ids.setdefault(entry_id, set()).add(med_id)
    med = coordinator.get_medication(med_id)
    if med and med.get("med_type") == MED_TYPE_AS_NEEDED:
        return [
            MedicationNextAvailableSensor(coordinator, entry_id, med_id),
            MedicationLastTakenSensor(coordinator, entry_id, med_id),
            MedicationStreakSensor(coordinator, entry_id, med_id),
            MedicationTakenTodaySensor(coordinator, entry_id, med_id),
            MedicationStockSensor(coordinator, entry_id, med_id),
        ]
    return [
        MedicationNextDoseSensor(coordinator, entry_id, med_id),
        MedicationLastTakenSensor(coordinator, entry_id, med_id),
        MedicationStreakSensor(coordinator, entry_id, med_id),
        MedicationTakenTodaySensor(coordinator, entry_id, med_id),
        MedicationStockSensor(coordinator, entry_id, med_id),
    ]


# ---------------------------------------------------------------------------
# Base entity
# ---------------------------------------------------------------------------


class MedicationBaseSensor(CoordinatorEntity[MedicationCoordinator], SensorEntity):
    """Base class for medication sensors."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MedicationCoordinator,
        entry_id: str,
        med_id: str,
        suffix: str,
    ) -> None:
        super().__init__(coordinator)
        self._med_id = med_id
        self._entry_id = entry_id
        self._role = suffix
        self._attr_translation_key = self._role
        self._attr_unique_id = f"{entry_id}_{med_id}_{suffix}"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, f"{entry_id}_{med_id}")},
            name=self._med_name,
            manufacturer="Medication Monitoring",
        )

    @property
    def _medication_attributes(self):
        return medication_attributes(self.coordinator, self._entry_id, self._med_id, self._role)

    @property
    def extra_state_attributes(self):
        return self._medication_attributes

    @property
    def _med_name(self) -> str:
        med = self.coordinator.get_medication(self._med_id)
        return med["name"] if med else "Unknown"

    @property
    def _state_data(self) -> dict[str, Any]:
        return self.coordinator.get_med_state(self._med_id)

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and bool(
            self.coordinator.get_medication(self._med_id)
        )


# ---------------------------------------------------------------------------
# Next dose sensor
# ---------------------------------------------------------------------------


class MedicationNextDoseSensor(MedicationBaseSensor):
    """Sensor showing the next scheduled dose time."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "next_dose"

    def __init__(
        self, coordinator: MedicationCoordinator, entry_id: str, med_id: str
    ) -> None:
        super().__init__(coordinator, entry_id, med_id, SUFFIX_NEXT_DOSE)

    @property
    def name(self) -> str:
        return entity_name(self._med_name, "Next Dose", self)

    @property
    def native_value(self) -> datetime | None:
        next_dose_str = self._state_data.get(ATTR_NEXT_DOSE)
        if next_dose_str:
            return dt_util.parse_datetime(next_dose_str)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._state_data
        return {
            **self._medication_attributes,
            ATTR_TIMES: data.get(ATTR_TIMES, []),
            ATTR_SCHEDULED_TIME: data.get("next_dose_time"),
            ATTR_DOSE: data.get(ATTR_DOSE, ""),
            ATTR_NOTES: data.get(ATTR_NOTES, ""),
            "interval_days": data.get("interval_days", 1),
            "dose_window_hours": data.get("dose_window_hours"),
            "open_slot": data.get("open_slot"),
            "open_since": data.get("open_since"),
            "window_ends_at": data.get("window_ends_at"),
        }


# ---------------------------------------------------------------------------
# Last taken sensor
# ---------------------------------------------------------------------------


class MedicationLastTakenSensor(MedicationBaseSensor):
    """Sensor showing when the medication was last taken."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "last_taken"

    def __init__(
        self, coordinator: MedicationCoordinator, entry_id: str, med_id: str
    ) -> None:
        super().__init__(coordinator, entry_id, med_id, SUFFIX_LAST_TAKEN)

    @property
    def name(self) -> str:
        return entity_name(self._med_name, "Last Taken", self)

    @property
    def native_value(self) -> datetime | None:
        last_taken_str = self._state_data.get(ATTR_LAST_TAKEN)
        if last_taken_str:
            return dt_util.parse_datetime(last_taken_str)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._state_data
        return {
            **self._medication_attributes,
            ATTR_TAKEN_TODAY: data.get(ATTR_TAKEN_TODAY, 0),
            ATTR_SKIPPED_TODAY: data.get(ATTR_SKIPPED_TODAY, 0),
            ATTR_DOSE: data.get(ATTR_DOSE, ""),
        }


# ---------------------------------------------------------------------------
# Streak sensor
# ---------------------------------------------------------------------------


class MedicationStreakSensor(MedicationBaseSensor):
    """Days in a row without a missed dose window."""

    # A streak can drop back to zero, so it is a measurement, not a counter.
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "days"
    _attr_translation_key = "streak"

    def __init__(
        self, coordinator: MedicationCoordinator, entry_id: str, med_id: str
    ) -> None:
        super().__init__(coordinator, entry_id, med_id, SUFFIX_STREAK)

    @property
    def name(self) -> str:
        return entity_name(self._med_name, "Streak", self)

    @property
    def native_value(self) -> int:
        return self._state_data.get(ATTR_STREAK, 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._state_data
        return {
            **self._medication_attributes,
            "streak_since": data.get("streak_since"),
            "last_missed": data.get("last_missed"),
            "adherence_percent": data.get("adherence_percent"),
            "taken_last_30_days": data.get("taken_recent", 0),
            "missed_last_30_days": data.get("missed_recent", 0),
        }

    @property
    def icon(self) -> str:
        streak = self.native_value
        if streak >= 30:
            return "mdi:fire-circle"
        if streak >= 7:
            return "mdi:fire"
        return "mdi:pill"


# ---------------------------------------------------------------------------
# Taken today sensor
# ---------------------------------------------------------------------------


class MedicationTakenTodaySensor(MedicationBaseSensor):
    """Sensor showing how many doses have been taken today."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "doses"
    _attr_icon = "mdi:pill-multiple"
    _attr_translation_key = "taken_today"

    def __init__(
        self, coordinator: MedicationCoordinator, entry_id: str, med_id: str
    ) -> None:
        super().__init__(coordinator, entry_id, med_id, SUFFIX_TAKEN_TODAY)

    @property
    def name(self) -> str:
        return entity_name(self._med_name, "Taken Today", self)

    @property
    def native_value(self) -> int:
        return self._state_data.get(ATTR_TAKEN_TODAY, 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._state_data
        return {
            **self._medication_attributes,
            "doses_scheduled_today": data.get("doses_scheduled_today", 0),
            ATTR_SKIPPED_TODAY: data.get(ATTR_SKIPPED_TODAY, 0),
            "scheduled_today": data.get("scheduled_today", True),
        }


# ---------------------------------------------------------------------------
# PRN: Next available sensor
# ---------------------------------------------------------------------------


class MedicationNextAvailableSensor(MedicationBaseSensor):
    """Sensor showing when a PRN medication can next be taken."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "next_available"

    def __init__(
        self, coordinator: MedicationCoordinator, entry_id: str, med_id: str
    ) -> None:
        super().__init__(coordinator, entry_id, med_id, SUFFIX_NEXT_AVAILABLE)

    @property
    def name(self) -> str:
        return entity_name(self._med_name, "Next Available", self)

    @property
    def native_value(self) -> datetime | None:
        next_available_str = self._state_data.get("next_available")
        if next_available_str:
            return dt_util.parse_datetime(next_available_str)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._state_data
        return {
            **self._medication_attributes,
            "is_available": data.get("is_available", True),
            "doses_taken_today": data.get("doses_taken_today", 0),
            "doses_taken_24h": data.get("doses_taken_24h", 0),
            "as_needed_max_per_day": data.get("as_needed_max_per_day"),
            "as_needed_max_per_24h": data.get("as_needed_max_per_24h"),
            "as_needed_min_hours": data.get("as_needed_min_hours"),
            ATTR_DOSE: data.get(ATTR_DOSE, ""),
            ATTR_NOTES: data.get(ATTR_NOTES, ""),
        }


# ---------------------------------------------------------------------------
# Stock sensor
# ---------------------------------------------------------------------------


class MedicationStockSensor(MedicationBaseSensor):
    """Sensor showing the current stock level for a medication, when tracked."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:package-variant"
    _attr_translation_key = "stock"

    def __init__(
        self, coordinator: MedicationCoordinator, entry_id: str, med_id: str
    ) -> None:
        super().__init__(coordinator, entry_id, med_id, SUFFIX_STOCK)

    @property
    def name(self) -> str:
        return entity_name(self._med_name, "Stock", self)

    @property
    def native_value(self) -> float | None:
        data = self._state_data
        if not data.get("stock_tracking_enabled"):
            return None
        return data.get(ATTR_CURRENT_STOCK)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self._state_data
        return {
            **self._medication_attributes,
            "stock_tracking_enabled": data.get("stock_tracking_enabled", False),
            "stock_per_dose": data.get("stock_per_dose"),
            "stock_low_threshold": data.get("stock_low_threshold"),
            ATTR_DOSE: data.get(ATTR_DOSE, ""),
        }
