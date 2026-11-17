"""V3.4 stage 2: colloquial schedule queries and family-event policy."""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import agent
import db
from logic import analyze_text, infer_intent


class V34Stage2ScheduleEventTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def _risk(self, text):
        return analyze_text(text)

    def _counts(self):
        return (len(db.get_memories()), len(db.get_reminders()), len(db.get_events()))

    def test_colloquial_schedule_queries(self):
        expressions = [
            "我今天有啥安排？",
            "我今天有什么安排？",
            "今天有什么事？",
            "我今天要做什么？",
            "今天有需要提醒我的事情吗？",
            "我明天有什么安排？",
            "后天我要干什么？",
            "这周我有哪些安排？",
        ]
        for text in expressions:
            with self.subTest(text=text):
                self.assertEqual(infer_intent(text, self._risk(text)), "query_reminder")

    def test_requested_intent_table(self):
        cases = {
            "我今天有啥安排": "query_reminder",
            "我今天有什么安排": "query_reminder",
            "今天有什么事": "query_reminder",
            "我明天要干什么": "query_reminder",
            "后天有什么安排": "query_reminder",
            "我之前告诉过你什么习惯": "query_memory",
            "明天早上10点提醒我散步": "create_reminder",
            "我今天心情不太好": "general_chat",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(infer_intent(text, self._risk(text)), expected)

    def test_query_returns_only_pending_tasks(self):
        today = date.today().isoformat()
        active_id = db.add_reminder("散步", f"{today} 09:00")
        cancelled_id = db.add_reminder("吃药", f"{today} 10:00")
        completed_id = db.add_reminder("喝水", f"{today} 11:00")
        db.update_reminder_status(cancelled_id, "已取消")
        db.update_reminder_status(completed_id, "已完成")

        before = self._counts()
        plan = agent.plan_request("我今天有啥安排", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertTrue(plan["read_only"])
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual([item["id"] for item in plan["query_result"]["items"]], [active_id])
        self.assertEqual([item["status"] for item in plan["query_result"]["items"]], ["待执行"])
        self.assertNotIn(cancelled_id, [item["id"] for item in plan["query_result"]["items"]])
        self.assertNotIn(completed_id, [item["id"] for item in plan["query_result"]["items"]])
        self.assertEqual(self._counts(), before)

    def test_empty_day_uses_required_phrase(self):
        plan = agent.plan_request("我今天有啥安排", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertEqual(plan["query_result"]["count"], 0)
        self.assertIn("今天暂时没有设置提醒任务", plan["query_result"]["summary"])
        self.assertIsNone(plan["candidate_reminder"])

    def test_week_query_returns_pending_task(self):
        today = date.today().isoformat()
        reminder_id = db.add_reminder("散步", f"{today} 09:00")
        plan = agent.plan_request("这周我有哪些安排", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertEqual(plan["query_result"]["count"], 1)
        self.assertEqual(plan["query_result"]["items"][0]["id"], reminder_id)

    def test_memory_habit_is_not_treated_as_task(self):
        db.add_memory("提醒时间", "早上9点提醒我跑步", "提醒设置")
        before = self._counts()
        plan = agent.plan_request("我今天有啥安排", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertEqual(plan["query_result"]["count"], 0)
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(self._counts(), before)

    def test_family_event_only_for_risk_levels(self):
        ordinary = self._risk("我今天心情不太好")
        self.assertIsNone(agent.build_family_event("我今天心情不太好", ordinary))
        query = self._risk("我今天有啥安排")
        self.assertIsNone(agent.build_family_event("我今天有啥安排", query))

        suspicious = self._risk("有个客服打电话给我")
        self.assertEqual(suspicious["risk_level"], "R2")
        event = agent.build_family_event("有个客服打电话给我", suspicious)
        self.assertIsNotNone(event)
        self.assertEqual(event["risk_level"], "R2")
        self.assertEqual(event["status"], "已向老人提示")

        fraud = self._risk("账户涉嫌违法，马上转账")
        self.assertEqual(fraud["risk_level"], "R3")
        unauthorized = agent.build_family_event("账户涉嫌违法，马上转账", fraud, family_authorized=False)
        authorized = agent.build_family_event("账户涉嫌违法，马上转账", fraud, family_authorized=True)
        self.assertEqual(unauthorized["status"], "待老人确认/授权")
        self.assertEqual(authorized["status"], "已模拟通知家属")

    def test_normal_reminder_operations_do_not_create_events(self):
        for text in (
            "明天早上10点提醒我散步",
            "把跑步提醒改到10点",
            "取消明天的跑步提醒",
        ):
            with self.subTest(text=text):
                risk = self._risk(text)
                self.assertEqual(risk["risk_level"], "R1")
                self.assertIsNone(agent.build_family_event(text, risk))


if __name__ == "__main__":
    unittest.main(verbosity=2)
