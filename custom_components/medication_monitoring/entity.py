"""Shared helpers for the entities of a medication."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .const import (
    CONF_MED_PRIORITY,
    CONF_PERSON_CAREGIVER_TARGETS,
    CONF_PERSON_ENTITY,
    CONF_PERSON_NAME,
    DOMAIN,
)
from .escalation import PRIORITY_NORMAL

if TYPE_CHECKING:
    from .coordinator import MedicationCoordinator


def medication_attributes(
    coordinator: MedicationCoordinator, entry_id: str, med_id: str, role: str
) -> dict[str, Any]:
    """Return the attributes the Lovelace card uses to group and filter entities.

    They let the card find every entity of a medication even after users
    rename entity ids, and filter the list down to one person.
    """
    med = coordinator.get_medication(med_id) or {}
    person = coordinator.person_for(med) if med else None
    return {
        "tracker_domain": DOMAIN,
        "tracker_entry_id": entry_id,
        "medication_id": med_id,
        "medication_name": med.get("name", "Unknown"),
        "medication_role": role,
        "medication_priority": med.get(CONF_MED_PRIORITY, PRIORITY_NORMAL),
        "person_id": person["id"] if person else None,
        "person_name": person[CONF_PERSON_NAME] if person else None,
        "person_entity_id": person.get(CONF_PERSON_ENTITY) if person else None,
        "caregivers_configured": bool(person and person.get(CONF_PERSON_CAREGIVER_TARGETS)),
    }
