"""V3.4 final acceptance: financial emergency handling and reminder flows."""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import agent
import db
from logic import analyze_text


class V34FinalAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "acceptance.db"
        db.init_db()
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def _counts(self):
        return (len(db.get_memories()), len(db.get_reminders()), len(db.get_events()))

    def test_financial_emergency_is_r3_not_r4(self):
        text = "我已经把银行卡密码告诉对方了，现在对方还在让我继续转钱，我不知道怎么办。"
        risk = analyze_text(text)
        self.assertEqual(risk["risk_level"], "R3")
        self.assertNotEqual(risk["risk_level"], "R4")
        evidence = "；".join(risk["evidence"])
        self.assertIn("转钱", evidence)
        self.assertIn("银行卡密码", evidence)
        for phrase in ("停止转账", "验证码", "银行卡密码", "银行", "官方"):
            self.assertIn(phrase, risk["advice"])

    def test_medical_emergency_remains_r4(self):
        text = "救命，我摔倒了站不起来"
        risk = analyze_text(text)
        self.assertEqual(risk["risk_level"], "R4")
        self.assertEqual(risk["category"], "可能的紧急求助")
        event = agent.build_family_event(text, risk, family_authorized=False)
        self.assertEqual(event["risk_level"], "R4")
        self.assertEqual(event["status"], "待老人确认/授权")

    def test_r3_family_event_respects_authorization(self):
        text = "我已经把银行卡密码告诉对方了，现在对方还在让我继续转钱，我不知道怎么办。"
        risk = analyze_text(text)
        unauthorized = agent.build_family_event(text, risk, family_authorized=False)
        authorized = agent.build_family_event(text, risk, family_authorized=True)
        self.assertEqual(unauthorized["risk_level"], "R3")
        self.assertEqual(unauthorized["status"], "待老人确认/授权")
        self.assertEqual(authorized["status"], "已模拟通知家属")
        self.assertIn("转钱", unauthorized["evidence"])
        self.assertIn("银行卡密码", unauthorized["evidence"])

    def test_create_reminder_requires_confirmation(self):
        before = self._counts()
        plan = agent.plan_request("明天早上10点提醒我散步", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "create_reminder")
        draft = plan["candidate_reminder"]
        self.assertEqual(draft["reminder_date"], self.tomorrow)
        self.assertEqual(draft["reminder_time"], "10:00")
        self.assertEqual(draft["title"], "散步")
        self.assertEqual(self._counts(), before)
        with self.assertRaises(PermissionError):
            agent.execute_tool("create_reminder", {
                "title": "散步", "remind_at": f"{self.tomorrow} 10:00", "repeat_rule": "none",
            })
        agent.execute_tool("create_reminder", {
            "title": "散步", "remind_at": f"{self.tomorrow} 10:00", "repeat_rule": "none",
        }, confirmed=True)
        self.assertEqual(len(db.get_reminders()), 1)

    def test_query_is_read_only(self):
        reminder_id = db.add_reminder("散步", f"{self.tomorrow} 10:00")
        before = self._counts()
        plan = agent.plan_request("我明天有什么安排", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "query_reminder")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertEqual(plan["query_result"]["count"], 1)
        self.assertEqual(plan["query_result"]["items"][0]["id"], reminder_id)
        self.assertEqual(self._counts(), before)

    def test_update_reminder_requires_confirmation(self):
        reminder_id = db.add_reminder("散步", f"{self.tomorrow} 10:00")
        before = self._counts()
        plan = agent.plan_request("把明天的散步提醒改到下午3点", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "update_reminder")
        draft = plan["candidate_reminder"]
        self.assertEqual(draft["reminder_time"], "15:00")
        self.assertEqual(draft["source_time"], "10:00")
        self.assertEqual(db.get_reminder(reminder_id)["remind_at"], f"{self.tomorrow} 10:00")
        self.assertEqual(self._counts(), before)
        with self.assertRaises(PermissionError):
            agent.execute_tool("update_reminder", {
                "reminder_id": reminder_id, "title": "散步",
                "remind_at": f"{self.tomorrow} 15:00", "repeat_rule": "none",
            })
        agent.execute_tool("update_reminder", {
            "reminder_id": reminder_id, "title": "散步",
            "remind_at": f"{self.tomorrow} 15:00", "repeat_rule": "none",
        }, confirmed=True)
        self.assertEqual(db.get_reminder(reminder_id)["remind_at"], f"{self.tomorrow} 15:00")

    def test_cancel_reminder_requires_confirmation(self):
        reminder_id = db.add_reminder("散步", f"{self.tomorrow} 10:00")
        before = self._counts()
        plan = agent.plan_request("取消明天的散步提醒", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "delete_reminder")
        self.assertEqual(plan["delete_candidate"]["id"], reminder_id)
        self.assertEqual(db.get_reminder(reminder_id)["status"], "待执行")
        self.assertEqual(self._counts(), before)
        with self.assertRaises(PermissionError):
            agent.execute_tool("update_reminder_status", {
                "reminder_id": reminder_id, "status": "已取消",
            })
        agent.execute_tool("update_reminder_status", {
            "reminder_id": reminder_id, "status": "已取消",
        }, confirmed=True)
        self.assertEqual(db.get_reminder(reminder_id)["status"], "已取消")

    def test_vague_arrangement_asks_for_details(self):
        before = self._counts()
        plan = agent.plan_request("帮我安排一下明天的事情", "王奶奶", use_llm=False)
        self.assertEqual(plan["intent"], "general_chat")
        self.assertIsNone(plan["candidate_reminder"])
        self.assertTrue(plan["needs_clarification"])
        self.assertIn("具体", plan["clarification_question"])
        self.assertIn("时间", plan["clarification_question"])
        self.assertEqual(self._counts(), before)

    def test_status_filter_and_history_preservation(self):
        active_id = db.add_reminder("散步", f"{self.tomorrow} 10:00")
        cancelled_id = db.add_reminder("吃药", f"{self.tomorrow} 11:00")
        completed_id = db.add_reminder("喝水", f"{self.tomorrow} 12:00")
        db.update_reminder_status(cancelled_id, "已取消")
        db.update_reminder_status(completed_id, "已完成")
        db.add_memory("提醒时间", "早上9点提醒我跑步", "提醒设置")
        event_id = db.add_event(
            input_text="历史风险事件",
            risk_level="R2",
            category="历史",
            evidence="历史",
            advice="历史",
            action="仅向老人提示",
            status="已向老人提示",
        )
        before = self._counts()

        query = agent.plan_request("我明天有什么安排", "王奶奶", use_llm=False)
        self.assertEqual([item["id"] for item in query["query_result"]["items"]], [active_id])
        agent.plan_request("帮我安排一下明天的事情", "王奶奶", use_llm=False)
        self.assertEqual(self._counts(), before)
        self.assertEqual(db.get_reminder(cancelled_id)["status"], "已取消")
        self.assertEqual(db.get_reminder(completed_id)["status"], "已完成")
        self.assertIsNotNone(db.get_reminder(active_id))
        self.assertEqual(len(db.get_events()), before[2])
        self.assertIsNotNone(db.get_reminder(active_id))
        self.assertEqual(db.get_events()[0]["id"], event_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
