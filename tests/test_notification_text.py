"""Notification regression tests; run with python -m unittest discover -s tests."""

import importlib.util
from pathlib import Path
from string import Formatter
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch


ROOT = Path(__file__).resolve().parents[1] / "custom_components/medication_monitoring"
# Load the notification modules without running integration setup or requiring HA.
PACKAGE = "_medication_notification_tests"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package


def load_module(name):
    spec = importlib.util.spec_from_file_location(f"{PACKAGE}.{name}", ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


const = load_module("const")
text = load_module("notification_text")
coordinator_module = ModuleType(f"{PACKAGE}.coordinator")
core = ModuleType("homeassistant.core")
core.HomeAssistant = Mock
core.callback = lambda function: function
with patch.dict(sys.modules, {
    "homeassistant": ModuleType("homeassistant"),
    "homeassistant.core": core,
    "homeassistant.helpers": Mock(),
    "homeassistant.util": Mock(),
    "homeassistant.util.dt": Mock(),
    f"{PACKAGE}.coordinator": coordinator_module,
}):
    notify = load_module("notify")


class NotificationTemplateTests(unittest.TestCase):
    def test_defaults_and_saved_defaults_follow_system_language(self):
        for key, english in text.ENGLISH_TEMPLATES.items():
            german = text.GERMAN_TEMPLATES[key]
            for language in ("de", "de-DE", "de-AT", "de_CH", "DE"):
                for config in ({}, {key: english}, {key: german}):
                    with self.subTest(key=key, language=language, config=config):
                        self.assertEqual(text.notification_template(config, key, language), german)

    def test_english_fallback_and_language_changes(self):
        for key, english in text.ENGLISH_TEMPLATES.items():
            for language in ("en", "en-GB", "fr", "", None):
                with self.subTest(key=key, language=language):
                    self.assertEqual(text.notification_template({}, key, language), english)
                    self.assertEqual(text.notification_template(
                        {key: text.GERMAN_TEMPLATES[key]}, key, language
                    ), english)

    def test_custom_text_and_explicit_empty_text_are_preserved(self):
        for key in text.ENGLISH_TEMPLATES:
            for custom in ("Bitte {medication} einnehmen!", ""):
                for language in ("de", "en"):
                    self.assertEqual(text.notification_template({key: custom}, key, language), custom)

    def test_translations_preserve_all_placeholders(self):
        def fields(template):
            return {field for _, field, _, _ in Formatter().parse(template) if field}

        self.assertEqual(text.ENGLISH_TEMPLATES.keys(), text.GERMAN_TEMPLATES.keys())
        for key, english in text.ENGLISH_TEMPLATES.items():
            self.assertEqual(fields(english), fields(text.GERMAN_TEMPLATES[key]))


DUE_AT = "2026-11-20T08:00:00+01:00"


def notifier_for(med, config, person=None, language="en"):
    """Build a notifier around a fake coordinator and record service calls."""
    hass = SimpleNamespace(
        config=SimpleNamespace(language=language),
        bus=Mock(), services=SimpleNamespace(async_call=AsyncMock()),
        config_entries=SimpleNamespace(async_entries=lambda _: []),
    )
    coordinator = SimpleNamespace(
        notification_config=config,
        medications=[med],
        get_medication=lambda _: med,
        get_med_state=lambda _: {},
        person_for=lambda _: person,
    )
    return notify.MedicationNotifier(hass, coordinator), hass.services.async_call


def payloads(call):
    return [c.args[2] for c in call.call_args_list if c.args[2].get("message") != "clear_notification"]


class NotificationDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_alert_types_send_localized_payloads(self):
        med = {"id": "test-med", "name": "Testmedikament", "dose": "10 mg"}
        placeholders = {
            "medication": med["name"], "dose": med["dose"], "time": "08:00",
            "overdue_since": "08:00", "stock": "2",
        }
        base_state = {"open_slot": "2026-11-20T08:00", "open_since": DUE_AT,
                      "next_dose": DUE_AT, "next_slot": "2026-11-21T08:00", "current_stock": 2}
        states = {
            "due": {**base_state, "is_due_now": True},
            "overdue": {**base_state, "is_overdue": True, "overdue_since": DUE_AT},
            "due_soon": {**base_state, "is_due_soon": True},
            "low_stock": {**base_state, "is_low_stock": True},
            "taken": base_state,
        }
        for kind in const.NOTIF_SOUND_KEYS_BY_TYPE:
            for language, templates in (("de-DE", text.GERMAN_TEMPLATES), ("fr", text.ENGLISH_TEMPLATES)):
                for ios in (False, True):
                    with self.subTest(kind=kind, language=language, ios=ios):
                        config = {
                            **text.ENGLISH_TEMPLATES,
                            "notify_target": "notify.mobile_app_test",
                            f"{kind}_enabled": True,
                        }
                        notifier, call = notifier_for(med, config, language=language)
                        state = states[kind]
                        notifier._coordinator.get_med_state = lambda _, state=state: state
                        with patch.object(notify, "_is_ios", return_value=ios):
                            if kind == "taken":
                                await notifier.async_notify_taken(med["id"])
                            else:
                                await notifier.async_check_and_notify({med["id"]: state})
                        payload = payloads(call)[-1]
                        self.assertEqual(payload["title"], templates[f"{kind}_title"].format(**placeholders))
                        self.assertEqual(payload["message"], templates[f"{kind}_message"].format(**placeholders))
                        if kind in ("due", "overdue", "due_soon"):
                            self.assertEqual(payload["data"]["actions"], [{
                                "action": "MTC_TAKEN_test-med",
                                "title": "Als eingenommen markieren" if language == "de-DE" else "Mark taken",
                            }])
                            self.assertEqual(payload["data"]["tag"], "medication_monitoring_reminder_test-med")


class EscalationDeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.med = {"id": "insulin", "name": "Insulin", "dose": "8 IE", "priority": "critical"}
        self.person = {
            "id": "p1", "name": "Oma", "notify_targets": ["notify.mobile_app_oma"],
            "caregiver_targets": ["notify.mobile_app_seb"], "escalation_profile": "relentless",
        }
        self.config = {"notify_target": "notify.persistent_notification"}

    def overdue_state(self, minutes_late):
        return {"open_slot": "2026-11-20T08:00", "open_since": DUE_AT, "is_overdue": True,
                "overdue_since": DUE_AT, "window_ends_at": "2026-11-21T08:00:00+01:00",
                "minutes": minutes_late}

    async def run_tick(self, notifier, state, minutes_late):
        from datetime import datetime, timedelta
        now = datetime.fromisoformat(DUE_AT) + timedelta(minutes=minutes_late)
        with patch.object(notify.dt_util, "now", return_value=now), \
                patch.object(notify, "_is_ios", return_value=False):
            await notifier.async_check_and_notify({self.med["id"]: state})

    async def test_relentless_reminders_go_to_person_and_are_always_loud(self):
        notifier, call = notifier_for(self.med, self.config, self.person)
        for minute in (10, 12, 15, 20):
            await self.run_tick(notifier, self.overdue_state(minute), minute)
        reminders = [c for c in call.call_args_list if c.args[1] == "mobile_app_oma"]
        # every 5 minutes: 10, 15 and 20 — the tick at 12 is too early
        self.assertEqual(len(reminders), 3)
        for reminder in reminders:
            self.assertEqual(reminder.args[2]["data"]["channel"], const.ANDROID_CRITICAL_CHANNEL)

    async def test_caregiver_alert_missed_and_all_clear(self):
        notifier, call = notifier_for(self.med, self.config, self.person)
        await self.run_tick(notifier, self.overdue_state(20), 20)
        self.assertFalse([c for c in call.call_args_list if c.args[1] == "mobile_app_seb"])

        await self.run_tick(notifier, self.overdue_state(31), 31)
        caregiver = [c.args[2] for c in call.call_args_list if c.args[1] == "mobile_app_seb"]
        self.assertEqual(len(caregiver), 1)
        self.assertIn("Oma", caregiver[0]["title"])
        self.assertEqual(caregiver[0]["data"]["tag"], "medication_monitoring_caregiver_insulin")

        await self.run_tick(notifier, self.overdue_state(45), 45)
        self.assertEqual(len([c for c in call.call_args_list if c.args[1] == "mobile_app_seb"]), 1)

        await notifier.async_notify_taken(self.med["id"])
        caregiver = payloads(call)[-1]
        self.assertEqual(caregiver["title"], "Oma took Insulin")

    async def test_missed_important_dose_is_reported_once(self):
        self.med["priority"] = "important"
        self.person["escalation_profile"] = "standard"
        notifier, call = notifier_for(self.med, self.config, self.person)
        await self.run_tick(notifier, self.overdue_state(5), 5)
        missed_state = {"open_slot": None, "missed_slots": ["2026-11-20T08:00"],
                        "window_ends_at": None}
        await self.run_tick(notifier, missed_state, 1440)
        await self.run_tick(notifier, missed_state, 1441)
        missed = [p for p in payloads(call) if p["title"].endswith("missed Insulin")]
        self.assertEqual(len(missed), 1)
        self.assertIn("08:00", missed[0]["message"])

    def test_apple_devices_are_detected_from_mobile_app_registrations(self):
        entries = [
            SimpleNamespace(data={"device_name": "Omas iPhone", "os_name": "iOS"}),
            SimpleNamespace(data={"device_name": "Pixel 9", "os_name": "Android"}),
        ]
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda _: entries))
        def slug(value):
            return value.lower().replace(" ", "_")

        with patch.object(notify, "slugify", side_effect=slug):
            self.assertTrue(notify._is_ios(hass, "notify.mobile_app_omas_iphone"))
            self.assertFalse(notify._is_ios(hass, "notify.mobile_app_pixel_9"))
            self.assertFalse(notify._is_ios(hass, "notify.persistent_notification"))


if __name__ == "__main__":
    unittest.main()
