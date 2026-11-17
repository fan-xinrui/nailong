"""Regression tests for explicit reminder-modification intent routing."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import agent
import db
from reminder_logic import find_reminder_conflicts, infer_source_reminder_id


class ReminderUpdateIntentTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "test.db"
        db.init_db()
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.id_afternoon = db.add_reminder("散步", f"{self.tomorrow} 16:00")
        self.id_morning = db.add_reminder("散步", f"{self.tomorrow} 09:00", allow_duplicate=True)
        db.add_reminder("跑步", f"{self.tomorrow} 09:00", "daily")

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def _user_text(self):
        return "把明天16:00的散步提醒改到15:00；明天9:00的散步提醒保留，跑步提醒不动。"

    def test_local_fallback_routes_explicit_change_to_update_intent(self):
        result = agent.plan_request(self._user_text(), "王奶奶", use_llm=False)
        self.assertEqual(result["intent"], "update_reminder")
        self.assertEqual(result["candidate_reminder"]["operation"], "update_reminder")
        self.assertEqual(result["candidate_reminder"]["title"], "散步")
        self.assertEqual(result["candidate_reminder"]["reminder_date"], self.tomorrow)
        self.assertEqual(result["candidate_reminder"]["reminder_time"], "15:00")
        self.assertEqual(result["candidate_reminder"]["repeat_rule"], "none")

    def test_llm_general_label_is_corrected_by_local_change_parser(self):
        fake_response = json.dumps({
            "intent": "general",
            "response": "我理解您的要求。",
            "reminder_title": "散步",
            "reminder_date": self.tomorrow,
            "reminder_time": "15:00",
            "repeat_rule": "none",
            "needs_clarification": False,
            "clarification_question": "",
        }, ensure_ascii=False)
        config = {
            "LLM_API_KEY": "test-key-not-real",
            "LLM_BASE_URL": "https://example.invalid/v1",
            "LLM_MODEL": "test-model",
        }
        with patch.dict(os.environ, config, clear=False), patch("agent._post_chat", return_value=fake_response):
            result = agent.plan_request(self._user_text(), "王奶奶", use_llm=True)
        self.assertEqual(result["intent"], "update_reminder")
        self.assertEqual(result["source"], "大模型结构化规划 + 本地修改指令校验")
        self.assertEqual(result["candidate_reminder"]["reminder_time"], "15:00")
        self.assertTrue(any("本地修改指令校验覆盖" in item for item in result["trace"]))

    def test_source_time_selects_16_reminder_not_09_reminder(self):
        result = agent.plan_request(self._user_text(), "王奶奶", use_llm=False)
        draft = result["candidate_reminder"]
        conflicts = find_reminder_conflicts(
            draft["title"], f"{draft['reminder_date']} {draft['reminder_time']}",
            draft["repeat_rule"], db.get_reminders(status="待执行", limit=500)
        )
        selected = infer_source_reminder_id(self._user_text(), f"{draft['reminder_date']} {draft['reminder_time']}", conflicts)
        self.assertEqual(selected, self.id_afternoon)
        self.assertNotEqual(selected, self.id_morning)

    def test_missing_target_time_asks_instead_of_drafting_fake_time(self):
        result = agent.plan_request("把明天16:00的散步提醒改一下", "王奶奶", use_llm=False)
        self.assertEqual(result["intent"], "update_reminder")
        self.assertIsNone(result["candidate_reminder"])
        self.assertTrue(result["needs_clarification"])
        self.assertIn("修改后的目标时间", result["clarification_question"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
