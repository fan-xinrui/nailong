"""V3.4 stage 1: intent separation, task queries, and write protection."""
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
from logic import analyze_text, infer_intent


class V34Stage1Tests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "test.db"
        db.init_db()
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()
        db.add_memory("提醒时间", "早上9点提醒我跑步", "提醒设置")
        self.cancelled_id = db.add_reminder("我要干什么", f"{self.tomorrow} 09:00")
        db.update_reminder_status(self.cancelled_id, "已取消")
        self.active_id = db.add_reminder("跑步", f"{self.tomorrow} 09:00", "daily")

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def _risk(self, text):
        return analyze_text(text)

    def _counts(self):
        return (
            len(db.get_memories()),
            len(db.get_reminders()),
            len(db.get_events()),
        )

    def test_intent_classification_targets_requested_set(self):
        cases = {
            "我明天要干什么？": "query_reminder",
            "明天有什么安排？": "query_reminder",
            "今天有什么提醒？": "query_reminder",
            "我之前说过什么习惯？": "query_memory",
            "记住我每天早上跑步": "add_memory",
            "明天早上9点提醒我跑步": "create_reminder",
            "以后每天早上9点提醒我跑步": "create_reminder",
            "把跑步提醒改到10点": "update_reminder",
            "取消明天的跑步提醒": "delete_reminder",
            "明天": "general_chat",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(infer_intent(text, self._risk(text)), expected)

    def test_tomorrow_question_queries_tasks_not_memory(self):
        before = self._counts()
        plan = agent.plan_request("我明天要干什么？", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertTrue(plan["read_only"])
        self.assertEqual(plan["query_result"]["count"], 1)
        self.assertEqual([item["id"] for item in plan["query_result"]["items"]], [self.active_id])
        self.assertNotIn(self.cancelled_id, [item["id"] for item in plan["query_result"]["items"]])
        self.assertIn("跑步", plan["response"])
        self.assertEqual(self._counts(), before)

    def test_saved_habit_does_not_create_or_imply_a_task(self):
        nested = tempfile.TemporaryDirectory()
        old_path = db.DB_PATH
        db.DB_PATH = Path(nested.name) / "memory_only.db"
        db.init_db()
        db.add_memory("提醒时间", "早上9点提醒我跑步", "提醒设置")
        before = self._counts()
        plan = agent.plan_request("我明天要干什么？", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(plan["query_result"]["count"], 0)
        self.assertIn("没有", plan["response"])
        self.assertEqual(self._counts(), before)
        db.DB_PATH = old_path
        nested.cleanup()

    def test_tomorrow_arrangement_question_is_read_only(self):
        before = self._counts()
        plan = agent.plan_request("明天有什么安排？", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(plan["query_result"]["count"], 1)
        self.assertEqual(self._counts(), before)

    def test_today_query_excludes_cancelled_and_other_days(self):
        plan = agent.plan_request("今天有什么提醒？", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertEqual(plan["query_result"]["count"], 0)
        self.assertIn("没有", plan["response"])
        ids = [item["id"] for item in plan["query_result"]["items"]]
        self.assertNotIn(self.cancelled_id, ids)

    def test_memory_query_reads_memory_without_writing(self):
        before = self._counts()
        plan = agent.plan_request("我之前说过什么习惯？", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_memory")
        self.assertTrue(plan["read_only"])
        self.assertIn("早上9点提醒我跑步", plan["response"])
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(self._counts(), before)

    def test_explicit_memory_add_saves_memory_not_task(self):
        before_memories, before_reminders, _ = self._counts()
        plan = agent.plan_request("记住我每天早上跑步", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "add_memory")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertIsNotNone(plan.get("memory_saved"))
        self.assertIn("长期记忆", plan["response"])
        self.assertIn("不会自动创建", plan["response"])
        self.assertEqual(len(db.get_memories()), before_memories + 1)
        self.assertEqual(len(db.get_reminders()), before_reminders)

    def test_create_reminder_is_draft_only_until_confirmed(self):
        before = self._counts()
        plan = agent.plan_request("明天早上9点提醒我跑步", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "create_reminder")
        draft = plan["candidate_reminder"]
        self.assertEqual(draft["title"], "跑步")
        self.assertEqual(draft["reminder_date"], self.tomorrow)
        self.assertEqual(draft["reminder_time"], "09:00")
        self.assertEqual(self._counts(), before)
        with self.assertRaises(PermissionError):
            agent.execute_tool("create_reminder", {
                "title": "跑步",
                "remind_at": f"{self.tomorrow} 09:00",
                "repeat_rule": "none",
            })

    def test_recurring_create_draft_keeps_daily_rule(self):
        before = self._counts()
        plan = agent.plan_request("以后每天早上9点提醒我跑步", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "create_reminder")
        self.assertEqual(plan["candidate_reminder"]["reminder_time"], "09:00")
        self.assertEqual(plan["candidate_reminder"]["repeat_rule"], "daily")
        self.assertEqual(self._counts(), before)

    def test_update_without_source_time_uses_unique_title_match(self):
        before = self._counts()
        plan = agent.plan_request("把跑步提醒改到10点", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "update_reminder")
        draft = plan["candidate_reminder"]
        self.assertIsNotNone(draft)
        self.assertEqual(draft["title"], "跑步")
        self.assertEqual(draft["reminder_time"], "10:00")
        self.assertEqual(draft["reminder_date"], self.tomorrow)
        self.assertEqual(draft["repeat_rule"], "daily")
        self.assertEqual(draft["source_time"], "09:00")
        self.assertEqual(self._counts(), before)

    def test_cancel_requires_confirmation_and_keeps_status(self):
        before = self._counts()
        plan = agent.plan_request("取消明天的跑步提醒", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "delete_reminder")
        self.assertTrue(plan["read_only"])
        self.assertIsNotNone(plan["delete_candidate"])
        self.assertEqual(plan["delete_candidate"]["id"], self.active_id)
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(db.get_reminder(self.active_id)["status"], "待执行")
        self.assertEqual(self._counts(), before)
        with self.assertRaises(PermissionError):
            agent.execute_tool("update_reminder_status", {
                "reminder_id": self.active_id,
                "status": "已取消",
            })
        agent.execute_tool("update_reminder_status", {
            "reminder_id": self.active_id,
            "status": "已取消",
        }, confirmed=True)
        self.assertEqual(db.get_reminder(self.active_id)["status"], "已取消")

    def test_cancel_without_target_does_not_guess(self):
        before = self._counts()
        plan = agent.plan_request("取消提醒", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "delete_reminder")
        self.assertIsNone(plan["delete_candidate"])
        self.assertTrue(plan["needs_clarification"])
        self.assertEqual(self._counts(), before)

    def test_bare_date_is_general_chat_without_draft(self):
        before = self._counts()
        plan = agent.plan_request("明天", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "general_chat")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(self._counts(), before)

    def test_general_chat_never_writes_memory_or_task(self):
        before = self._counts()
        plan = agent.plan_request("今天天气真好", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "general_chat")
        self.assertIsNone(plan.get("memory_saved"))
        self.assertEqual(self._counts(), before)

    def test_query_tool_is_read_only(self):
        before = self._counts()
        result = agent.execute_tool("query_reminders", {"text": "明天"})
        self.assertTrue(result["read_only"])
        self.assertEqual(result["count"], 1)
        self.assertEqual(self._counts(), before)

    def test_add_memory_tool_requires_confirmation(self):
        before = len(db.get_memories())
        with self.assertRaises(PermissionError):
            agent.execute_tool("add_memory", {"key": "偏好", "value": "喜欢安静"})
        self.assertEqual(len(db.get_memories()), before)
        agent.execute_tool("add_memory", {"key": "偏好", "value": "喜欢安静"}, confirmed=True)
        self.assertEqual(len(db.get_memories()), before + 1)

    def test_query_is_not_sent_to_llm(self):
        env = {
            "LLM_API_KEY": "test-key-not-real",
            "LLM_BASE_URL": "https://example.invalid/v1",
            "LLM_MODEL": "test-model",
        }
        with patch.dict(os.environ, env, clear=False), patch(
            "agent._post_chat", side_effect=AssertionError("query must not call model")
        ):
            plan = agent.plan_request("我明天要干什么？", "王奶奶", use_llm=True)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertEqual(plan["source"], "本地提醒任务查询（只读）")

    def test_llm_cannot_create_from_bare_date(self):
        fake_response = json.dumps({
            "intent": "create_reminder",
            "response": "我帮您创建明天的提醒。",
            "reminder_title": "跑步",
            "reminder_date": self.tomorrow,
            "reminder_time": "09:00",
            "repeat_rule": "none",
            "needs_clarification": False,
            "clarification_question": "",
        }, ensure_ascii=False)
        env = {
            "LLM_API_KEY": "test-key-not-real",
            "LLM_BASE_URL": "https://example.invalid/v1",
            "LLM_MODEL": "test-model",
        }
        with patch.dict(os.environ, env, clear=False), patch("agent._post_chat", return_value=fake_response):
            plan = agent.plan_request("明天", "王奶奶", use_llm=True)
        self.assertEqual(plan["intent"], "general_chat")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertIn("拦截", plan["source"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
