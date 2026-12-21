"""Notification engine for Medication Monitoring.

Reminders go to the person a medication belongs to (or the global target for
unassigned medications). While a dose stays open they escalate according to
the person's profile, and family members ("caregivers") are told when an
important dose is late, when it was missed and when it was finally taken.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.util import slugify
import homeassistant.util.dt as dt_util

from .const import (
    ANDROID_CRITICAL_CHANNEL,
    ANDROID_SILENT_CHANNEL,
    ANDROID_SILENT_IMPORTANCE,
    CAREGIVER_NOTIFICATION_TAG_PREFIX,
    CONF_MED_PRIORITY,
    CONF_NOTIF_DUE_ENABLED,
    CONF_NOTIF_DUE_MESSAGE,
    CONF_NOTIF_DUE_SOON_ENABLED,
    CONF_NOTIF_DUE_SOON_MESSAGE,
    CONF_NOTIF_DUE_SOON_TITLE,
    CONF_NOTIF_DUE_TITLE,
    CONF_NOTIF_LOW_STOCK_ENABLED,
    CONF_NOTIF_LOW_STOCK_MESSAGE,
    CONF_NOTIF_LOW_STOCK_TITLE,
    CONF_NOTIF_OVERDUE_ENABLED,
    CONF_NOTIF_OVERDUE_MAX_REPEATS,
    CONF_NOTIF_OVERDUE_MESSAGE,
    CONF_NOTIF_OVERDUE_REPEAT_MINUTES,
    CONF_NOTIF_OVERDUE_TITLE,
    CONF_NOTIF_OVERRIDE_DUE,
    CONF_NOTIF_OVERRIDE_DUE_SOON,
    CONF_NOTIF_OVERRIDE_LOW_STOCK,
    CONF_NOTIF_OVERRIDE_OVERDUE,
    CONF_NOTIF_OVERRIDE_TAKEN,
    CONF_NOTIF_OVERRIDES,
    CONF_NOTIF_TAKEN_ENABLED,
    CONF_NOTIF_TAKEN_MESSAGE,
    CONF_NOTIF_TAKEN_TITLE,
    CONF_NOTIF_TARGET,
    CONF_PERSON_CAREGIVER_TARGETS,
    CONF_PERSON_ESCALATION,
    CONF_PERSON_NAME,
    CONF_PERSON_NOTIFY_TARGETS,
    DEFAULT_ANDROID_IMPORTANCE,
    DEFAULT_ANDROID_SOUND_MODE,
    DEFAULT_IOS_SOUND_MODE,
    DEFAULT_IOS_SOUND_NAME,
    DEFAULT_NOTIFY_TARGET,
    DEFAULT_OVERDUE_MAX_REPEATS,
    DEFAULT_OVERDUE_REPEAT_MINUTES,
    IOS_CRITICAL_SOUND,
    MED_TYPE_AS_NEEDED,
    NOTIF_SOUND_KEYS_BY_TYPE,
    REMINDER_NOTIFICATION_TAG_PREFIX,
    SOUND_MODE_CRITICAL,
    SOUND_MODE_NONE,
    SOUND_MODE_TIME_SENSITIVE,
)
from .escalation import (
    PRIORITY_CRITICAL,
    PRIORITY_NORMAL,
    PROFILE_STANDARD,
    EscalationProfile,
    caregiver_alert_due,
    caregiver_notified_on_miss,
    get_profile,
    should_send_reminder,
    uses_critical_sound,
)
from .notification_text import caregiver_template, mark_taken_title, notification_template

if TYPE_CHECKING:
    from .coordinator import MedicationCoordinator

_LOGGER = logging.getLogger(__name__)

ACTION_MARK_TAKEN_PREFIX = "MTC_TAKEN_"
_APPLE_SYSTEMS = ("ios", "ipados", "macos")


def _is_ios(hass: HomeAssistant, target: str) -> bool:
    """Return True if the notify target belongs to an Apple device.

    Reads the mobile_app registration data instead of scanning the device
    registry, whose `devices` mapping is deprecated.
    """
    if not target.startswith("notify.mobile_app_"):
        return False
    service = target.split(".", 1)[1]
    for entry in hass.config_entries.async_entries("mobile_app"):
        if f"mobile_app_{slugify(entry.data.get('device_name', ''))}" != service:
            continue
        os_name = str(entry.data.get("os_name", "")).lower()
        manufacturer = str(entry.data.get("manufacturer", "")).lower()
        return os_name in _APPLE_SYSTEMS or manufacturer == "apple"
    return False


def _build_action_data(
    is_ios: bool, med_id: str, tag: str, language: str | None = "en"
) -> dict[str, Any]:
    """Build platform-appropriate action data for an actionable notification."""
    # The medication id travels in the action identifier and comes back in
    # the event. The tag makes a repeat replace the previous notification
    # instead of stacking, and lets a taken dose dismiss it remotely.
    actions = [
        {"action": f"{ACTION_MARK_TAKEN_PREFIX}{med_id}", "title": mark_taken_title(language)},
    ]
    if is_ios:
        return {
            "actions": actions,
            "push": {"category": "MEDICATION_MONITORING_ALERT"},
            "tag": tag,
        }
    return {"actions": actions, "tag": tag, "persistent": False}


def _apply_sound(
    data: dict[str, Any],
    notif_config: dict[str, Any],
    sound_keys: tuple[str, str, str, str],
    is_ios: bool,
    force_critical: bool = False,
) -> None:
    """Mutate `data` in place per the configured (or forced) sound mode."""
    ios_mode_key, ios_name_key, android_mode_key, android_importance_key = sound_keys
    if is_ios:
        mode = SOUND_MODE_CRITICAL if force_critical else notif_config.get(
            ios_mode_key, DEFAULT_IOS_SOUND_MODE
        )
        if mode == SOUND_MODE_CRITICAL:
            data["push"] = {
                **data.get("push", {}),
                "sound": IOS_CRITICAL_SOUND,
                "interruption-level": "critical",
            }
        elif mode == SOUND_MODE_TIME_SENSITIVE:
            sound_name = notif_config.get(ios_name_key) or DEFAULT_IOS_SOUND_NAME
            data["push"] = {
                **data.get("push", {}),
                "sound": sound_name,
                "interruption-level": "time-sensitive",
            }
        elif mode == SOUND_MODE_NONE:
            data["push"] = {**data.get("push", {}), "sound": ""}
        return

    mode = SOUND_MODE_CRITICAL if force_critical else notif_config.get(
        android_mode_key, DEFAULT_ANDROID_SOUND_MODE
    )
    if mode == SOUND_MODE_CRITICAL:
        data["channel"] = ANDROID_CRITICAL_CHANNEL
        data["importance"] = "high" if force_critical else notif_config.get(
            android_importance_key, DEFAULT_ANDROID_IMPORTANCE
        )
        # Channel and importance only shape how a delivered notification
        # looks; getting past Doze also needs FCM high-priority delivery.
        data["priority"] = "high"
        data["ttl"] = 0
    elif mode == SOUND_MODE_NONE:
        data["channel"] = ANDROID_SILENT_CHANNEL
        data["importance"] = ANDROID_SILENT_IMPORTANCE


@dataclass
class _OpenDoseProgress:
    """What has already been sent for the currently open dose of a medication."""

    slot: str
    due_sent: bool = False
    reminders_sent: int = 0
    last_reminder: datetime | None = None
    caregiver_alerted: bool = False


class MedicationNotifier:
    """Fires HA notifications based on medication state changes."""

    def __init__(self, hass: HomeAssistant, coordinator: MedicationCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._progress: dict[str, _OpenDoseProgress] = {}
        # Slot each medication last got a "due soon" heads-up for.
        self._due_soon_slot: dict[str, str] = {}
        # Low stock is a lasting condition: only re-arm once stock recovers.
        self._low_stock_fired: set[str] = set()
        self._unsub_action: Any = None
        self._register_action_listener()

    # ------------------------------------------------------------------
    # Action listener
    # ------------------------------------------------------------------

    def _register_action_listener(self) -> None:
        """Listen for actionable notification responses from the mobile app."""

        @callback
        def _handle_action(event: Any) -> None:
            action = event.data.get("action", "")
            if not action.startswith(ACTION_MARK_TAKEN_PREFIX):
                return
            med_id = action[len(ACTION_MARK_TAKEN_PREFIX):]
            if not med_id or not self._coordinator.get_medication(med_id):
                return
            _LOGGER.debug("Notification action %s received for med %s", action, med_id)
            self._hass.async_create_task(self._coordinator.async_mark_taken(med_id))

        self._unsub_action = self._hass.bus.async_listen(
            "mobile_app_notification_action", _handle_action
        )

    def unsubscribe(self) -> None:
        """Clean up the event listener on unload."""
        if self._unsub_action is not None:
            self._unsub_action()
            self._unsub_action = None

    # ------------------------------------------------------------------
    # Targets
    # ------------------------------------------------------------------

    def _person(self, med: dict[str, Any]) -> dict[str, Any] | None:
        return self._coordinator.person_for(med)

    def _reminder_targets(self, med: dict[str, Any]) -> list[str]:
        person = self._person(med)
        targets = list(person.get(CONF_PERSON_NOTIFY_TARGETS, [])) if person else []
        if targets:
            return targets
        return [self._coordinator.notification_config.get(CONF_NOTIF_TARGET, DEFAULT_NOTIFY_TARGET)]

    def _caregiver_targets(self, med: dict[str, Any]) -> list[str]:
        person = self._person(med)
        return list(person.get(CONF_PERSON_CAREGIVER_TARGETS, [])) if person else []

    def _profile(self, med: dict[str, Any]) -> EscalationProfile:
        person = self._person(med)
        return get_profile(person.get(CONF_PERSON_ESCALATION) if person else PROFILE_STANDARD)

    # ------------------------------------------------------------------
    # Public entry points
    # ------------------------------------------------------------------

    async def async_check_and_notify(
        self, states: dict[str, dict[str, Any]] | None = None
    ) -> None:
        """Called each coordinator tick — check state and fire pending notifications."""
        notif_config = self._coordinator.notification_config
        now = dt_util.now()
        for med in self._coordinator.medications:
            state = (states or {}).get(med["id"]) or self._coordinator.get_med_state(med["id"])
            overrides = med.get(CONF_NOTIF_OVERRIDES, {})
            await self._check_low_stock(med, state, notif_config, overrides)
            if med.get("med_type") == MED_TYPE_AS_NEEDED:
                continue
            await self._check_missed(med, state)
            await self._check_due_soon(med, state, notif_config, overrides)
            await self._check_open_dose(med, state, notif_config, overrides, now)

    async def async_notify_taken(self, med_id: str) -> None:
        """Called immediately when a dose is marked taken."""
        med = self._coordinator.get_medication(med_id)
        if not med:
            return
        await self._close_open_dose(med, tell_caregivers=True)

        notif_config = self._coordinator.notification_config
        overrides = med.get(CONF_NOTIF_OVERRIDES, {})
        enabled = overrides.get(
            CONF_NOTIF_OVERRIDE_TAKEN, notif_config.get(CONF_NOTIF_TAKEN_ENABLED, False)
        )
        if enabled:
            await self._send_reminder(
                med,
                "taken",
                CONF_NOTIF_TAKEN_TITLE,
                CONF_NOTIF_TAKEN_MESSAGE,
                self._coordinator.get_med_state(med_id),
                actionable=False,
            )

    async def async_notify_skipped(self, med_id: str) -> None:
        """Called immediately when a dose is marked skipped."""
        med = self._coordinator.get_medication(med_id)
        if med:
            await self._close_open_dose(med, tell_caregivers=False)

    async def async_alert_caregivers_now(
        self, med: dict[str, Any], message: str | None
    ) -> bool:
        """Send a caregiver alert on demand (service call or card button)."""
        if not self._caregiver_targets(med):
            return False
        await self._send_caregiver(med, "alert", custom_message=message)
        progress = self._progress.get(med["id"])
        if progress is not None:
            progress.caregiver_alerted = True
        return True

    async def _close_open_dose(self, med: dict[str, Any], tell_caregivers: bool) -> None:
        """Dismiss pending reminders once a dose has been dealt with."""
        progress = self._progress.pop(med["id"], None)
        await self._clear(self._reminder_targets(med), _reminder_tag(med["id"]))
        if progress is None or not progress.caregiver_alerted:
            return
        await self._clear(self._caregiver_targets(med), _caregiver_tag(med["id"]))
        if tell_caregivers:
            await self._send_caregiver(med, "resolved", actionable=False)

    # ------------------------------------------------------------------
    # Internal checkers
    # ------------------------------------------------------------------

    async def _check_open_dose(
        self,
        med: dict[str, Any],
        state: dict[str, Any],
        notif_config: dict[str, Any],
        overrides: dict[str, Any],
        now: datetime,
    ) -> None:
        """Handle the due notification, overdue reminders and caregiver alert."""
        med_id = med["id"]
        slot = state.get("open_slot")
        if not slot:
            self._progress.pop(med_id, None)
            return
        progress = self._progress.get(med_id)
        if progress is None or progress.slot != slot:
            progress = self._progress[med_id] = _OpenDoseProgress(slot=slot)

        profile = self._profile(med)
        priority = med.get(CONF_MED_PRIORITY, PRIORITY_NORMAL)

        if state.get("is_due_now") and not progress.due_sent:
            progress.due_sent = True
            if overrides.get(CONF_NOTIF_OVERRIDE_DUE, notif_config.get(CONF_NOTIF_DUE_ENABLED, True)):
                await self._send_reminder(
                    med, "due", CONF_NOTIF_DUE_TITLE, CONF_NOTIF_DUE_MESSAGE, state,
                    force_critical=priority == PRIORITY_CRITICAL,
                )

        # Choosing a stricter profile for a person is an explicit wish to be
        # nagged, so it turns reminders on even if the global switch is off.
        reminders_enabled = overrides.get(
            CONF_NOTIF_OVERRIDE_OVERDUE,
            profile.key != PROFILE_STANDARD or notif_config.get(CONF_NOTIF_OVERDUE_ENABLED, False),
        )
        if state.get("is_overdue") and reminders_enabled and should_send_reminder(
            profile,
            progress.reminders_sent,
            progress.last_reminder,
            now,
            notif_config.get(CONF_NOTIF_OVERDUE_REPEAT_MINUTES, DEFAULT_OVERDUE_REPEAT_MINUTES),
            notif_config.get(CONF_NOTIF_OVERDUE_MAX_REPEATS, DEFAULT_OVERDUE_MAX_REPEATS),
        ):
            progress.reminders_sent += 1
            progress.last_reminder = now
            await self._send_reminder(
                med, "overdue", CONF_NOTIF_OVERDUE_TITLE, CONF_NOTIF_OVERDUE_MESSAGE, state,
                force_critical=uses_critical_sound(profile, priority, progress.reminders_sent),
            )

        opened = _parse(state.get("open_since"))
        if (
            not progress.caregiver_alerted
            and opened is not None
            and self._caregiver_targets(med)
            and caregiver_alert_due(profile, priority, opened, now)
        ):
            progress.caregiver_alerted = True
            await self._send_caregiver(med, "alert", state=state)

    async def _check_missed(self, med: dict[str, Any], state: dict[str, Any]) -> None:
        """Report a dose whose window just closed without it being taken."""
        progress = self._progress.get(med["id"])
        if progress is None or progress.slot == state.get("open_slot"):
            return
        if progress.slot not in state.get("missed_slots", []):
            return
        self._progress.pop(med["id"], None)
        await self._clear(self._reminder_targets(med), _reminder_tag(med["id"]))
        priority = med.get(CONF_MED_PRIORITY, PRIORITY_NORMAL)
        if caregiver_notified_on_miss(priority) and self._caregiver_targets(med):
            await self._send_caregiver(med, "missed", state=state, missed_slot=progress.slot)

    async def _check_due_soon(
        self,
        med: dict[str, Any],
        state: dict[str, Any],
        notif_config: dict[str, Any],
        overrides: dict[str, Any],
    ) -> None:
        slot = state.get("next_slot")
        if not state.get("is_due_soon") or not slot or self._due_soon_slot.get(med["id"]) == slot:
            return
        enabled = overrides.get(
            CONF_NOTIF_OVERRIDE_DUE_SOON, notif_config.get(CONF_NOTIF_DUE_SOON_ENABLED, False)
        )
        if not enabled:
            return
        self._due_soon_slot[med["id"]] = slot
        await self._send_reminder(
            med, "due_soon", CONF_NOTIF_DUE_SOON_TITLE, CONF_NOTIF_DUE_SOON_MESSAGE, state
        )

    async def _check_low_stock(
        self,
        med: dict[str, Any],
        state: dict[str, Any],
        notif_config: dict[str, Any],
        overrides: dict[str, Any],
    ) -> None:
        med_id = med["id"]
        if not state.get("is_low_stock"):
            self._low_stock_fired.discard(med_id)
            return
        if med_id in self._low_stock_fired:
            return
        enabled = overrides.get(
            CONF_NOTIF_OVERRIDE_LOW_STOCK, notif_config.get(CONF_NOTIF_LOW_STOCK_ENABLED, False)
        )
        if not enabled:
            return
        self._low_stock_fired.add(med_id)
        await self._send_reminder(
            med, "low_stock", CONF_NOTIF_LOW_STOCK_TITLE, CONF_NOTIF_LOW_STOCK_MESSAGE, state,
            actionable=False,
        )

    # ------------------------------------------------------------------
    # Send
    # ------------------------------------------------------------------

    def _placeholders(self, med: dict[str, Any], state: dict[str, Any]) -> dict[str, str]:
        person = self._person(med)
        return {
            "medication": med["name"],
            "dose": med.get("dose", ""),
            "person": person[CONF_PERSON_NAME] if person else "",
            "time": _format_time(state.get("open_since") or state.get("next_dose")),
            "overdue_since": _format_time(state.get("overdue_since")),
            "window_end": _format_time(state.get("window_ends_at")),
            "stock": _format_stock(state.get("current_stock")),
        }

    async def _send_reminder(
        self,
        med: dict[str, Any],
        kind: str,
        title_key: str,
        message_key: str,
        state: dict[str, Any],
        actionable: bool = True,
        force_critical: bool = False,
    ) -> None:
        notif_config = self._coordinator.notification_config
        language = self._hass.config.language
        placeholders = self._placeholders(med, state)
        await self._send(
            self._reminder_targets(med),
            _render(notification_template(notif_config, title_key, language), placeholders),
            _render(notification_template(notif_config, message_key, language), placeholders),
            med_id=med["id"],
            tag=_reminder_tag(med["id"]) if actionable else None,
            sound_keys=NOTIF_SOUND_KEYS_BY_TYPE[kind],
            force_critical=force_critical,
        )

    async def _send_caregiver(
        self,
        med: dict[str, Any],
        kind: str,
        state: dict[str, Any] | None = None,
        missed_slot: str | None = None,
        custom_message: str | None = None,
        actionable: bool = True,
    ) -> None:
        state = state or self._coordinator.get_med_state(med["id"])
        placeholders = self._placeholders(med, state)
        if missed_slot:
            placeholders["time"] = missed_slot[-5:]
        title, message = caregiver_template(kind, self._hass.config.language)
        await self._send(
            self._caregiver_targets(med),
            _render(title, placeholders),
            custom_message or _render(message, placeholders),
            med_id=med["id"],
            tag=_caregiver_tag(med["id"]) if actionable else None,
            sound_keys=NOTIF_SOUND_KEYS_BY_TYPE["overdue"],
            force_critical=kind != "resolved"
            and med.get(CONF_MED_PRIORITY) == PRIORITY_CRITICAL,
        )

    async def _send(
        self,
        targets: list[str],
        title: str,
        message: str,
        med_id: str,
        tag: str | None,
        sound_keys: tuple[str, str, str, str],
        force_critical: bool = False,
    ) -> None:
        """Call each notify service with a payload fitting its platform."""
        notif_config = self._coordinator.notification_config
        for target in targets:
            domain, _, service = target.partition(".")
            if not service:
                _LOGGER.warning("Invalid notify target: %s", target)
                continue
            service_data: dict[str, Any] = {"title": title, "message": message}
            if target != DEFAULT_NOTIFY_TARGET:
                is_ios = _is_ios(self._hass, target)
                data: dict[str, Any] = {}
                if tag:
                    data.update(_build_action_data(is_ios, med_id, tag, self._hass.config.language))
                _apply_sound(data, notif_config, sound_keys, is_ios, force_critical)
                if data:
                    service_data["data"] = data
            try:
                await self._hass.services.async_call(domain, service, service_data, blocking=False)
            except Exception as err:  # noqa: BLE001 - one broken target must not stop the rest
                _LOGGER.error("Failed to send notification via %s: %s", target, err)

    async def _clear(self, targets: list[str], tag: str) -> None:
        """Dismiss a tagged notification on every mobile app target."""
        for target in targets:
            if not target.startswith("notify.mobile_app_"):
                continue
            try:
                await self._hass.services.async_call(
                    "notify",
                    target.split(".", 1)[1],
                    {
                        "message": "clear_notification",
                        # High priority so Android delivers the clear command
                        # promptly; iOS ignores these fields.
                        "data": {"tag": tag, "priority": "high", "ttl": 0},
                    },
                    blocking=False,
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.error("Failed to clear notification via %s: %s", target, err)


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _reminder_tag(med_id: str) -> str:
    return f"{REMINDER_NOTIFICATION_TAG_PREFIX}{med_id}"


def _caregiver_tag(med_id: str) -> str:
    return f"{CAREGIVER_NOTIFICATION_TAG_PREFIX}{med_id}"


def _render(template: str, placeholders: dict[str, str]) -> str:
    """Safely render a template string with placeholders."""
    try:
        return template.format(**placeholders)
    except (KeyError, ValueError, IndexError):
        return template


def _parse(iso_str: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(iso_str)) if iso_str else None
    except ValueError:
        return None


def _format_time(iso_str: Any) -> str:
    """Extract HH:MM from an ISO datetime string for display."""
    parsed = _parse(iso_str)
    return parsed.strftime("%H:%M") if parsed else ""


def _format_stock(value: Any) -> str:
    """Format a stock quantity for display, dropping a trailing .0."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
