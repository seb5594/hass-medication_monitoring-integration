"""Shared Home Assistant test cleanup for legacy Core releases."""

import pytest


@pytest.fixture(autouse=True)
async def unload_medication_entries(hass):
    """Unload integration entries so old Core releases cancel coordinator timers."""
    yield
    for entry in list(hass.config_entries.async_entries("medication_monitoring")):
        await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
