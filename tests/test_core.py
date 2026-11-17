"""Small offline smoke tests. Run: python tests/test_core.py"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import db
import agent
from logic import analyze_text


class FakeResponse:
    status_code = 200
    text = "ok"

    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{"message": {"content": json.dumps({
            "intent": "query_memory",
            "response": "王奶奶，我可以帮您查找已保存的偏好。",
            "reminder_title": "",
            "reminder_date": "",
            "reminder_time": "",
            "repeat_rule": "none",
            "needs_clarification": False,
            "clarification_question": ""
        }, ensure_ascii=False)}}]}


class V3CoreTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def test_memory_aware_reminder_plan_flags_conflict(self):
        db.add_memory("提醒时间", "每天上午九点提醒我跑步", "提醒设置")
        plan = agent.plan_request("提醒我明天去散步", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "create_reminder")
        self.assertEqual(plan["candidate_reminder"]["reminder_time"], "09:00")
        self.assertTrue(plan["candidate_reminder"]["memory_activity_conflict"])

    def test_side_effect_requires_confirmation(self):
        with self.assertRaises(PermissionError):
            agent.execute_tool("create_reminder", {"title": "散步", "remind_at": "2026-10-22 09:00"})
        result = agent.execute_tool(
            "create_reminder",
            {"title": "散步", "remind_at": "2026-10-22 09:00", "repeat_rule": "none"},
            confirmed=True,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(len(db.get_reminders()), 1)

    def test_status_update_is_allowlisted_and_confirmed(self):
        made = agent.execute_tool("create_reminder", {"title": "喝水", "remind_at": "2026-10-22 10:00"}, confirmed=True)
        with self.assertRaises(PermissionError):
            agent.execute_tool("update_reminder_status", {"reminder_id": made["reminder_id"], "status": "已完成"})
        agent.execute_tool("update_reminder_status", {"reminder_id": made["reminder_id"], "status": "已完成"}, confirmed=True)
        self.assertEqual(db.get_reminder(made["reminder_id"])["status"], "已完成")

    def test_known_fraud_phrase_keeps_deterministic_risk(self):
        risk = analyze_text("有人说我的账户涉嫌违法，让我马上把钱转到指定账户。")
        self.assertEqual(risk["risk_level"], "R3")

    def test_openai_compatible_planner_parses_structured_response(self):
        env = {
            "LLM_API_KEY": "test-key-not-real",
            "LLM_BASE_URL": "https://example.invalid/v1",
            "LLM_MODEL": "test-model",
        }
        with patch.dict(os.environ, env, clear=False), patch("agent.requests.post", return_value=FakeResponse()):
            plan = agent.plan_request("你应该怎么称呼我？", "王奶奶", use_llm=True)
        self.assertEqual(plan["source"], "大模型结构化规划")
        self.assertEqual(plan["intent"], "query_memory")

    def test_update_reminder_tool_requires_confirmation(self):
        reminder = agent.execute_tool(
            "create_reminder", {"title": "喝水", "remind_at": "2026-10-22 10:00"}, confirmed=True
        )
        with self.assertRaises(PermissionError):
            agent.execute_tool("update_reminder", {
                "reminder_id": reminder["reminder_id"], "title": "喝水",
                "remind_at": "2026-10-22 11:00", "repeat_rule": "none"
            })

    def test_tool_allowlist_blocks_unknown_tool(self):
        with self.assertRaises(ValueError):
            agent.execute_tool("run_shell", {"command": "echo unsafe"}, confirmed=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
