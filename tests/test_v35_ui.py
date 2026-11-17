"""V3.5 elderly-first UI regression tests."""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import db

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None


@unittest.skipUnless(AppTest is not None, "Streamlit is not installed in this Python")
class V35UITests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "v35_ui.db"
        db.init_db()
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def _app(self):
        app_test = AppTest.from_file(str(PROJECT / "app.py"), default_timeout=30)
        app_test.run()
        return app_test

    def _markdown(self, app_test):
        return "\n".join(item.value for item in app_test.markdown)

    def test_home_has_greeting_summary_and_quick_entries(self):
        app_test = self._app()
        text = self._markdown(app_test)
        self.assertNotIn("query_reminder", text)
        self.assertNotIn("general_chat", text)
        self.assertIn("今天的安排", text)
        self.assertIn("我可以帮您", text)
        self.assertEqual(len(app_test.chat_input), 1)
        labels = [button.label for button in app_test.button]
        self.assertIn("今天有什么安排？", labels)
        self.assertIn("帮我设置提醒", labels)
        self.assertIn("我想聊聊天", labels)
        self.assertIn("帮我看看这条信息是否可疑", labels)

    def test_emotional_message_gets_warm_reply_and_no_writes(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("我今天心情不太好，最近感觉有点累。").run()
        messages = app_test.session_state.get("v35_chat_messages", [])
        self.assertGreaterEqual(len(messages), 2)
        self.assertIn("愿意和我说说", messages[-1]["content"])
        self.assertEqual(messages[-1]["payload"]["intent"], "emotional_support")
        self.assertEqual(len(db.get_events()), 0)
        self.assertEqual(len(db.get_memories()), 0)
        self.assertEqual(len(db.get_reminders()), 0)
        self.assertNotIn("general_chat", self._markdown(app_test))

    def test_short_emotion_reply_continues_after_chat_quick_action(self):
        app_test = self._app()
        next(button for button in app_test.button if button.label == "我想聊聊天").click().run()
        app_test.chat_input[0].set_value("不好").run()
        messages = app_test.session_state.get("v35_chat_messages", [])
        self.assertEqual(messages[-1]["payload"]["intent"], "emotional_support")
        self.assertIn("确实不太顺心", messages[-1]["content"])
        self.assertEqual(len(db.get_reminders()), 0)
        self.assertEqual(len(db.get_memories()), 0)

    def test_emotional_support_overrides_generic_llm_planning(self):
        app_test = self._app()
        app_test.session_state["use_llm"] = True
        app_test.chat_input[0].set_value("我今天心情不太好").run()
        messages = app_test.session_state.get("v35_chat_messages", [])
        self.assertEqual(messages[-1]["payload"]["intent"], "emotional_support")
        self.assertIn("不太开心", messages[-1]["content"])
        self.assertNotIn("目前可以查询已有提醒", messages[-1]["content"])

    def test_quick_action_queries_today_without_draft(self):
        app_test = self._app()
        next(button for button in app_test.button if button.label == "今天有什么安排？").click().run()
        self.assertEqual(app_test.session_state.get("last_agent_result_v3")["intent"], "query_reminder")
        self.assertIsNone(app_test.session_state.get("pending_reminder_v3"))
        self.assertEqual(len(db.get_reminders()), 0)

    def test_create_shows_review_card_but_does_not_write(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("明天早上10点提醒我散步").run()
        self.assertIsNotNone(app_test.session_state.get("pending_reminder_v3"))
        self.assertEqual(len(db.get_reminders()), 0)
        labels = [button.label for button in app_test.button]
        self.assertIn("确认保存", labels)
        self.assertNotIn("create_reminder", self._markdown(app_test))

    def test_query_result_has_no_draft(self):
        db.add_reminder("散步", f"{self.tomorrow} 10:00")
        app_test = self._app()
        app_test.chat_input[0].set_value("我明天有什么安排").run()
        self.assertEqual(app_test.session_state.get("last_agent_result_v3")["intent"], "query_reminder")
        self.assertIsNone(app_test.session_state.get("pending_reminder_v3"))
        self.assertEqual(len(db.get_reminders()), 1)

    def test_debug_page_keeps_hidden_details(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("明天早上10点提醒我散步").run()
        app_test.switch_page("app_pages/debug.py").run()
        self.assertFalse(app_test.exception)
        metrics = {metric.label: metric.value for metric in app_test.metric}
        self.assertEqual(metrics.get("意图"), "create_reminder")
        text = self._markdown(app_test)
        self.assertIn("处理轨迹", text)
        self.assertIn("长期记忆检索", text)

    def test_family_page_shows_risk_event_and_simulation_label(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("账户涉嫌违法，请马上把钱转到指定账户").run()
        app_test.switch_page("app_pages/family.py").run()
        self.assertFalse(app_test.exception)
        text = self._markdown(app_test)
        self.assertIn("R3", text)
        self.assertIn("账户涉嫌违法", text)
        captions = "\n".join(item.value for item in app_test.caption)
        self.assertIn("本地模拟", captions)

    def test_r4_safety_message_is_not_hidden_by_emotional_reply(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("我不想活了").run()
        result = app_test.session_state.get("last_agent_result_v3")
        self.assertEqual(result["risk"]["risk_level"], "R4")
        self.assertIsNone(result.get("candidate_reminder"))
        self.assertEqual(len(db.get_reminders()), 0)
        self.assertEqual(len(db.get_events()), 1)

    def test_create_confirmation_writes_once(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("明天早上10点提醒我散步").run()
        next(item for item in app_test.checkbox if "我已核对" in item.label).check()
        next(button for button in app_test.button if button.label == "确认保存").click().run()
        self.assertFalse(app_test.exception)
        self.assertEqual(len(db.get_reminders()), 1)

    def test_update_confirmation_changes_time(self):
        reminder_id = db.add_reminder("散步", f"{self.tomorrow} 10:00")
        app_test = self._app()
        app_test.chat_input[0].set_value("把明天的散步提醒改到下午3点").run()
        self.assertEqual(app_test.session_state.get("last_agent_result_v3")["intent"], "update_reminder")
        next(item for item in app_test.checkbox if "我已核对" in item.label).check()
        next(button for button in app_test.button if button.label == "确认保存").click().run()
        next(item for item in app_test.checkbox if "我已查看" in item.label).check()
        next(button for button in app_test.button if button.label == "确认处理").click().run()
        self.assertFalse(app_test.exception)
        self.assertEqual(db.get_reminder(reminder_id)["remind_at"], f"{self.tomorrow} 15:00")

    def test_cancel_confirmation_changes_status(self):
        reminder_id = db.add_reminder("散步", f"{self.tomorrow} 10:00")
        app_test = self._app()
        app_test.chat_input[0].set_value("取消明天的散步提醒").run()
        next(item for item in app_test.checkbox if "我已核对编号" in item.label).check()
        next(button for button in app_test.button if button.label == "确认取消").click().run()
        self.assertFalse(app_test.exception)
        self.assertEqual(db.get_reminder(reminder_id)["status"], "已取消")

    def test_elder_risk_view_does_not_expose_internal_level(self):
        app_test = self._app()
        app_test.chat_input[0].set_value("账户涉嫌违法，请马上把钱转到指定账户").run()
        text = self._markdown(app_test)
        self.assertNotIn("R3", text)
        self.assertNotIn("fraud_analysis", text)
        self.assertTrue(app_test.error)

    def test_memory_and_reminder_pages_open(self):
        app_test = self._app()
        app_test.switch_page("app_pages/memory.py").run()
        self.assertFalse(app_test.exception)
        text = self._markdown(app_test)
        self.assertIn("长期记忆", text)
        app_test.switch_page("app_pages/reminders.py").run()
        self.assertFalse(app_test.exception)
        self.assertIn("提醒任务", self._markdown(app_test))

    def test_memory_create_and_delete(self):
        app_test = self._app()
        app_test.switch_page("app_pages/memory.py").run()
        app_test.text_input[0].set_value("称呼偏好")
        app_test.text_input[1].set_value("希望系统称呼我王奶奶")
        next(item for item in app_test.checkbox if "我确认" in item.label).check()
        next(button for button in app_test.button if button.label == "保存记忆").click().run()
        self.assertEqual(len(db.get_memories()), 1)
        next(button for button in app_test.button if button.label == "删除").click().run()
        self.assertEqual(len(db.get_memories()), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
