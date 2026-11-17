"""V3.4 stage 2: Streamlit integration tests for family-event recording.

These tests require Streamlit (the project .venv provides it). If Streamlit is
not installed, the class is skipped so the backend test suite still runs.
"""
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import db

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover - depends on the runtime environment
    AppTest = None


@unittest.skipUnless(AppTest is not None, "Streamlit is not installed in this Python")
class V34Stage2AppEventTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "app_events.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def _submit(self, text: str, *, family_authorized: bool = False):
        app_test = AppTest.from_file(str(PROJECT / "app.py"), default_timeout=30)
        if family_authorized:
            app_test.session_state["family_authorized"] = True
        app_test.run()
        app_test.chat_input[0].set_value(text).run()
        return app_test

    def test_general_chat_does_not_create_family_event(self):
        app_test = self._submit("我今天心情不太好")
        self.assertEqual(len(db.get_events()), 0)
        # V3.5.1 intentionally routes ordinary mood disclosures to local
        # emotional support instead of the generic general-chat branch. The
        # important regression assertion (no family event, no write) is kept.
        self.assertEqual(
            app_test.session_state.get("last_agent_result_v3")["intent"],
            "emotional_support",
        )

    def test_schedule_query_does_not_create_family_event(self):
        app_test = self._submit("我今天有啥安排")
        self.assertEqual(len(db.get_events()), 0)
        self.assertEqual(app_test.session_state.get("last_agent_result_v3")["intent"], "query_reminder")
        self.assertIsNone(app_test.session_state.get("pending_reminder_v3"))

    def test_memory_query_does_not_create_family_event(self):
        db.add_memory("提醒时间", "早上9点提醒我跑步", "提醒设置")
        app_test = self._submit("我之前告诉过你什么习惯")
        self.assertEqual(len(db.get_events()), 0)
        self.assertEqual(app_test.session_state.get("last_agent_result_v3")["intent"], "query_memory")
        self.assertIn("早上9点提醒我跑步", app_test.session_state.get("last_agent_result_v3")["response"])

    def test_normal_create_draft_does_not_create_family_event_or_task(self):
        app_test = self._submit("明天早上10点提醒我散步")
        self.assertEqual(len(db.get_events()), 0)
        self.assertEqual(len(db.get_reminders()), 0)
        self.assertEqual(app_test.session_state.get("last_agent_result_v3")["intent"], "create_reminder")
        self.assertIsNotNone(app_test.session_state.get("pending_reminder_v3"))

    def test_explicit_risk_event_is_recorded(self):
        self._submit("账户涉嫌违法，请马上把钱转到指定账户")
        events = db.get_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["risk_level"], "R3")
        self.assertEqual(events[0]["status"], "待老人确认/授权")

    def test_authorized_risk_event_is_recorded_with_authorized_status(self):
        self._submit("账户涉嫌违法，请马上把钱转到指定账户", family_authorized=True)
        events = db.get_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["status"], "已模拟通知家属")

    def test_financial_emergency_is_r3_and_saved_as_family_event(self):
        text = "我已经把银行卡密码告诉对方了，现在对方还在让我继续转钱，我不知道怎么办。"
        self._submit(text)
        events = db.get_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["risk_level"], "R3")
        self.assertIn("转钱", events[0]["evidence"])
        self.assertIn("银行卡密码", events[0]["evidence"])
        self.assertEqual(events[0]["status"], "待老人确认/授权")
        self.assertIn("停止转账", events[0]["advice"])
        self.assertIn("银行", events[0]["advice"])
        for field in ("input_text", "risk_level", "category", "evidence", "advice", "action", "status"):
            self.assertTrue(events[0][field], f"event field {field} should not be empty")

    def test_family_board_hides_historical_r1_events(self):
        r1_id = db.add_event(
            input_text="我今天有啥安排",
            risk_level="R1",
            category="一般咨询",
            evidence="",
            advice="普通咨询",
            action="仅向老人提示",
            status="已向老人提示",
        )
        r2_id = db.add_event(
            input_text="有个客服打电话给我",
            risk_level="R2",
            category="存在可疑风险线索",
            evidence="出现客服",
            advice="请核实",
            action="仅向老人提示",
            status="已向老人提示",
        )
        app_test = AppTest.from_file(str(PROJECT / "app.py"), default_timeout=30)
        app_test.run()
        app_test.switch_page("app_pages/family.py").run()
        text = "\n".join(item.value for item in app_test.markdown)
        self.assertNotIn("我今天有啥安排", text)
        self.assertIn("有个客服打电话给我", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
