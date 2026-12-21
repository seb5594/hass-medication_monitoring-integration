"""Persons, dose windows and caregiver alerts through the same UI flows users use."""

from unittest.mock import AsyncMock

import pytest

from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "medication_monitoring"


async def setup_entry(hass, monkeypatch):
    monkeypatch.setattr("custom_components.medication_monitoring.async_register_card", AsyncMock())
    entry = MockConfigEntry(domain=DOMAIN, title="Household")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def options_step(hass, flow, data):
    return await hass.config_entries.options.async_configure(flow["flow_id"], data)


async def test_person_medication_streak_and_caregivers(hass, monkeypatch):
    entry = await setup_entry(hass, monkeypatch)

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await options_step(hass, flow, {"action": "persons"})
    assert flow["step_id"] == "persons"
    flow = await options_step(hass, flow, {"action": "add"})
    assert flow["step_id"] == "person"
    flow = await options_step(hass, flow, {"name": "Oma", "escalation_profile": "persistent"})
    assert flow["step_id"] == "persons"
    flow = await options_step(hass, flow, {"action": "back"})

    coordinator = hass.data[DOMAIN][entry.entry_id]
    person_id = coordinator.persons[0]["id"]
    flow = await options_step(hass, flow, {"action": "add"})
    flow = await options_step(hass, flow, {
        "name": "Insulin", "dose": "8 IE", "med_type": "scheduled",
        "person_id": person_id, "priority": "critical",
    })
    assert flow["step_id"] == "add_medication_scheduled"
    flow = await options_step(hass, flow, {"times": "08:00", "start_date": "2026-13-01"})
    assert flow["errors"] == {"start_date": "invalid_date_format"}
    flow = await options_step(hass, flow, {"times": "08:00", "dose_window_hours": 12})
    assert flow["step_id"] == "init"
    await options_step(hass, flow, {"action": "done"})
    await hass.async_block_till_done()

    med = coordinator.medications[0]
    assert med["person_id"] == person_id
    assert med["priority"] == "critical"
    assert med["dose_window_hours"] == 12

    streak = next(
        state for state in hass.states.async_all("sensor")
        if state.attributes.get("medication_role") == "streak"
    )
    assert streak.attributes["person_name"] == "Oma"
    assert streak.attributes["medication_priority"] == "critical"
    assert streak.attributes["caregivers_configured"] is False

    await hass.services.async_call(
        DOMAIN, "mark_taken", {"medication_id": med["id"]}, blocking=True
    )
    assert coordinator.get_med_state(med["id"])["taken_today"] == 1

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "notify_caregivers", {"medication_id": med["id"]}, blocking=True
        )

    assert await coordinator.async_remove_person(person_id)
    assert coordinator.get_medication(med["id"])["person_id"] is None
