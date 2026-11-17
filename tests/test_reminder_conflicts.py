"""Reminder conflict checks. Run: python tests/test_reminder_conflicts.py"""
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import db
from reminder_logic import find_reminder_conflicts, normalize_title, infer_source_reminder_id


class ReminderConflictTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.old_path
        self.tempdir.cleanup()

    def test_aliases_normalize_to_same_activity(self):
        self.assertEqual(normalize_title("去遛弯"), "散步")
        self.assertEqual(normalize_title("散步"), "散步")

    def test_identical_one_time_reminder_is_flagged_and_db_blocks_duplicate(self):
        db.add_reminder("散步", "2026-10-22 15:00")
        matches = find_reminder_conflicts("去散步", "2026-10-22 15:00", "none", db.get_reminders(status="待执行"))
        self.assertEqual(len(matches), 1)
        self.assertTrue(matches[0]["same_schedule"])
        with self.assertRaisesRegex(ValueError, "检测到可能重复"):
            db.add_reminder("去散步", "2026-10-22 15:00")

    def test_same_activity_different_time_is_a_modification_candidate(self):
        db.add_reminder("散步", "2026-10-22 15:00")
        matches = find_reminder_conflicts("遛弯", "2026-10-22 09:00", "none", db.get_reminders(status="待执行"))
        self.assertEqual(len(matches), 1)
        self.assertFalse(matches[0]["same_schedule"])
        self.assertEqual(matches[0]["kind"], "same_task_different_schedule")

    def test_same_activity_at_different_time_requires_explicit_choice_to_add(self):
        db.add_reminder("散步", "2026-10-22 15:00")
        with self.assertRaisesRegex(ValueError, "检测到可能重复"):
            db.add_reminder("散步", "2026-10-22 09:00")
        second_id = db.add_reminder("散步", "2026-10-22 09:00", allow_duplicate=True)
        self.assertTrue(second_id > 0)

    def test_different_activities_are_not_merged(self):
        db.add_reminder("跑步", "2026-10-22 09:00", "daily")
        matches = find_reminder_conflicts("散步", "2026-10-22 09:00", "none", db.get_reminders(status="待执行"))
        self.assertEqual(matches, [])

    def test_daily_recurring_reminder_overlaps_one_time_occurrence(self):
        db.add_reminder("跑步", "2026-10-20 09:00", "daily")
        matches = find_reminder_conflicts("慢跑", "2026-10-22 09:00", "none", db.get_reminders(status="待执行"))
        self.assertEqual(len(matches), 1)
        self.assertTrue(matches[0]["same_schedule"])

    def test_update_preserves_record_and_checks_other_conflicts(self):
        a = db.add_reminder("散步", "2026-10-22 15:00")
        db.update_reminder(a, "散步", "2026-10-22 16:00", "none", "changed")
        self.assertEqual(db.get_reminder(a)["remind_at"], "2026-10-22 16:00")
        self.assertEqual(db.get_reminder(a)["status"], "待执行")

    def test_update_blocks_if_another_matching_reminder_would_remain(self):
        a = db.add_reminder("散步", "2026-10-22 15:00")
        db.add_reminder("散步", "2026-10-22 16:00", allow_duplicate=True)
        with self.assertRaisesRegex(ValueError, "修改后会与其他提醒在执行时间上重叠"):
            db.update_reminder(a, "散步", "2026-10-22 16:00", "none", "changed")


    def test_source_time_preselects_correct_reminder_not_lowest_id(self):
        # Lower ID is at 15:00, but the user's source reminder is the 09:00 entry.
        afternoon_id = db.add_reminder("散步", "2026-10-22 15:00")
        morning_id = db.add_reminder("散步", "2026-10-22 09:00", allow_duplicate=True)
        matches = find_reminder_conflicts("散步", "2026-10-22 16:00", "none", db.get_reminders(status="待执行"))
        chosen = infer_source_reminder_id(
            "把明天上午九点的散步提醒改到下午四点，保留原来下午三点的散步提醒",
            "2026-10-22 16:00", matches
        )
        self.assertEqual(chosen, morning_id)
        self.assertNotEqual(chosen, afternoon_id)

    def test_source_time_inference_returns_none_when_ambiguous(self):
        db.add_reminder("散步", "2026-10-22 09:00")
        db.add_reminder("散步", "2026-10-23 09:00", allow_duplicate=True)
        matches = find_reminder_conflicts("散步", "2026-10-22 16:00", "none", db.get_reminders(status="待执行"))
        # Same clock time on two records is ambiguous; don't guess.
        self.assertIsNone(infer_source_reminder_id(
            "把上午九点的散步提醒改到下午四点", "2026-10-22 16:00", matches
        ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
