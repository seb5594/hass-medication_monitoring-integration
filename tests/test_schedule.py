"""Dose window, streak and migration rules; run with python -m unittest discover -s tests."""

from datetime import date, datetime, timedelta
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1] / "custom_components/medication_monitoring"
PACKAGE = "_medication_schedule_tests"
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
escalation = load_module("escalation")
schedule = load_module("schedule")
migration = load_module("migration")

TZ = ZoneInfo("Europe/Berlin")


def at(day, clock):
    hour, minute = map(int, clock.split(":"))
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def taken(slot_key):
    return {"action": "taken", "slot": slot_key, "taken_at": "x", "date": slot_key[:10]}


def daily(*times, **extra):
    return schedule.Schedule.from_medication({"times": list(times), **extra})


class DoseWindowTests(unittest.TestCase):
    def test_daily_dose_stays_open_past_midnight_until_the_next_dose(self):
        slots = schedule.build_slots(daily("20:00"), [], at(20, "19:00"), at(21, "07:30"))
        current = schedule.open_slot(slots)
        self.assertEqual(current.key, "2026-12-20T20:00")
        self.assertEqual(current.window_end, at(21, "20:00"))

    def test_dose_is_missed_only_after_its_window(self):
        med = daily("08:00", dose_window_hours=4)
        slots = schedule.build_slots(med, [], at(20, "07:00"), at(20, "11:59"))
        self.assertEqual(slots[0].status, schedule.SLOT_OPEN)
        slots = schedule.build_slots(med, [], at(20, "07:00"), at(20, "12:00"))
        self.assertEqual(slots[0].status, schedule.SLOT_MISSED)

    def test_window_never_overlaps_the_next_dose(self):
        slots = schedule.build_slots(daily("08:00", "20:00"), [], at(20, "07:00"), at(20, "21:00"))
        self.assertEqual(slots[0].window_end, at(20, "20:00"))
        self.assertEqual([s.status for s in slots[:2]], [schedule.SLOT_MISSED, schedule.SLOT_OPEN])

    def test_old_entries_without_slot_are_matched_by_time(self):
        log = [{"action": "taken", "date": "2026-12-20", "scheduled_time": "08:00"},
               {"action": "taken", "date": "2026-12-20", "taken_at": at(20, "19:45").isoformat()}]
        slots = schedule.build_slots(daily("08:00", "20:00"), log, at(20, "07:00"), at(20, "21:00"))
        self.assertEqual([s.status for s in slots[:2]], [schedule.SLOT_TAKEN, schedule.SLOT_TAKEN])

    def test_every_n_days_for_long_intervals(self):
        med = daily("09:00", interval_days=30, start_date="2026-12-01")
        self.assertTrue(med.occurs_on(date(2026, 12, 31)))
        self.assertFalse(med.occurs_on(date(2026, 12, 30)))
        self.assertEqual(med.next_slot_after(at(2, "00:00")), at(31, "09:00"))

    def test_weekdays_are_respected(self):
        med = daily("08:00", days=[0])  # Mondays only; 2026-12-21 is a Monday
        self.assertEqual(med.next_slot_after(at(16, "12:00")), at(21, "08:00"))


class TargetSlotTests(unittest.TestCase):
    def setUp(self):
        self.slots = schedule.build_slots(daily("08:00", "20:00"), [], at(20, "07:00"), at(20, "09:00"))

    def test_open_dose_is_used_first(self):
        self.assertEqual(schedule.resolve_target_slot(self.slots, at(20, "09:00")).key, "2026-12-20T08:00")

    def test_next_dose_is_used_when_close(self):
        slots = schedule.build_slots(daily("08:00", "20:00"), [taken("2026-12-20T08:00")],
                                     at(20, "07:00"), at(20, "18:30"))
        self.assertEqual(schedule.resolve_target_slot(slots, at(20, "18:30")).key, "2026-12-20T20:00")
        slots = schedule.build_slots(daily("08:00", "20:00"), [taken("2026-12-20T08:00")],
                                     at(20, "07:00"), at(20, "12:00"))
        self.assertIsNone(schedule.resolve_target_slot(slots, at(20, "12:00")))

    def test_explicit_slot_and_time(self):
        self.assertEqual(schedule.resolve_target_slot(
            self.slots, at(20, "09:00"), requested_key="2026-12-20T20:00").key, "2026-12-20T20:00")
        self.assertEqual(schedule.resolve_target_slot(
            self.slots, at(20, "09:00"), requested_time="08:00").key, "2026-12-20T08:00")


class StreakTests(unittest.TestCase):
    def evaluate(self, log, start, now, carried=None):
        slots = schedule.build_slots(daily("08:00"), log, start, now)
        return schedule.evaluate_adherence(slots, now, carried)

    def test_streak_survives_midnight_while_the_dose_window_is_open(self):
        log = [taken(f"2026-12-{day}T08:00") for day in (18, 19, 20)]
        # Days are counted inclusively, so a dose on the 18th makes "1 day".
        self.assertEqual(self.evaluate(log, at(18, "00:00"), at(20, "09:00")).streak_days, 3)
        # Today's dose is still open after midnight: nothing is missed yet.
        result = self.evaluate(log, at(18, "00:00"), at(21, "10:00"))
        self.assertEqual(result.streak_days, 4)
        self.assertIsNone(result.last_missed)

    def test_missed_window_breaks_the_streak(self):
        log = [taken("2026-12-18T08:00"), taken("2026-12-20T08:00")]
        result = self.evaluate(log, at(18, "00:00"), at(20, "09:00"))
        self.assertEqual(result.streak_since, at(20, "08:00"))
        self.assertEqual(result.streak_days, 1)
        self.assertEqual(result.missed_recent, 1)
        self.assertEqual(result.adherence_percent, 67)

    def test_skipped_doses_do_not_break_the_streak(self):
        log = [taken("2026-12-18T08:00"),
               {"action": "skipped", "slot": "2026-12-19T08:00", "date": "2026-12-19"},
               taken("2026-12-20T08:00")]
        self.assertEqual(self.evaluate(log, at(18, "00:00"), at(20, "09:00")).streak_days, 3)

    def test_carried_streak_outlives_pruned_log_entries(self):
        result = self.evaluate([taken("2026-12-20T08:00")], at(20, "00:00"), at(20, "09:00"),
                               carried=at(1, "08:00"))
        self.assertEqual(result.streak_days, 20)

    def test_next_transition_is_the_next_status_change(self):
        slots = schedule.build_slots(daily("08:00"), [], at(20, "07:00"), at(20, "09:00"))
        self.assertEqual(schedule.next_transition(slots, at(20, "09:00")), at(21, "08:00"))


class EscalationTests(unittest.TestCase):
    def test_standard_profile_follows_global_settings(self):
        profile = escalation.get_profile("standard")
        now = at(20, "09:00")
        self.assertTrue(escalation.should_send_reminder(profile, 0, None, now, 30, 2))
        self.assertFalse(escalation.should_send_reminder(profile, 1, now - timedelta(minutes=29), now, 30, 2))
        self.assertTrue(escalation.should_send_reminder(profile, 1, now - timedelta(minutes=30), now, 30, 2))
        self.assertFalse(escalation.should_send_reminder(profile, 2, None, now, 30, 2))

    def test_relentless_profile_has_no_limit(self):
        profile = escalation.get_profile("relentless")
        now = at(20, "09:00")
        self.assertTrue(escalation.should_send_reminder(profile, 500, now - timedelta(minutes=5), now, 30, 2))

    def test_sound_escalation_and_critical_medications(self):
        persistent = escalation.get_profile("persistent")
        self.assertFalse(escalation.uses_critical_sound(persistent, "normal", 2))
        self.assertTrue(escalation.uses_critical_sound(persistent, "normal", 3))
        self.assertTrue(escalation.uses_critical_sound(escalation.get_profile("standard"), "critical", 1))

    def test_caregivers_hear_sooner_about_critical_medications(self):
        standard = escalation.get_profile("standard")
        due = at(20, "08:00")
        self.assertFalse(escalation.caregiver_alert_due(standard, "normal", due, due + timedelta(days=1)))
        self.assertFalse(escalation.caregiver_alert_due(standard, "critical", due, due + timedelta(minutes=59)))
        self.assertTrue(escalation.caregiver_alert_due(standard, "critical", due, due + timedelta(minutes=60)))
        self.assertTrue(escalation.caregiver_notified_on_miss("important"))
        self.assertFalse(escalation.caregiver_notified_on_miss("normal"))

    def test_unknown_profile_falls_back_to_standard(self):
        self.assertEqual(escalation.get_profile("nonsense").key, "standard")


class MigrationTests(unittest.TestCase):
    def test_upstream_data_keeps_its_calendar_streak(self):
        now = at(21, "07:00")
        data = {
            "medications": [{"id": "m1", "name": "Aspirin", "times": ["08:00"]}],
            "dose_log": {"m1": [{"date": f"2026-12-{day}", "action": "taken"} for day in (18, 19, 20)]},
        }
        migrated = migration.migrate_data(data, now)
        med = migrated["medications"][0]
        self.assertEqual(migrated["schema"], const.DATA_SCHEMA)
        self.assertEqual(migrated["persons"], [])
        self.assertEqual(med["tracking_since"], now.isoformat())
        self.assertEqual(med["streak_since"][:10], "2026-12-18")
        self.assertEqual(med["priority"], "normal")
        self.assertEqual(med["dose_window_hours"], 24)

    def test_current_data_is_left_alone(self):
        data = {"schema": const.DATA_SCHEMA, "medications": [{"id": "m1"}]}
        self.assertIs(migration.migrate_data(data, at(21, "07:00")), data)


if __name__ == "__main__":
    unittest.main()
