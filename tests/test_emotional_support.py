"""Regression tests for emotion intent detection and short-turn context handling."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

import db
import agent


class EmotionalSupportTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.old_db_path = db.DB_PATH
        db.DB_PATH = Path(self.tempdir.name) / "emotion_test.db"
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self.old_db_path
        self.tempdir.cleanup()

    def test_explicit_emotion_is_handled_before_llm(self):
        with patch("agent._post_chat", side_effect=AssertionError("emotion turn should not call LLM")):
            result = agent.plan_request("我今天心情不太好", "王奶奶", use_llm=True)
        self.assertEqual(result["intent"], "emotional_support")
        self.assertIn("愿意和我说说", result["response"])
        self.assertIsNone(result["candidate_reminder"])
        self.assertEqual(db.get_reminders(), [])

    def test_short_negative_reply_continues_emotion_conversation(self):
        context = [
            {"role": "user", "content": "我今天心情不太好"},
            {"role": "assistant", "content": "您好，王奶奶，愿意和我说说今天的事情吗？"},
            {"role": "user", "content": "明天什么安排"},
            {"role": "assistant", "content": "我帮您看了一下，找到这些安排：09:00 跑步。"},
            {"role": "assistant", "content": "好呀，我陪您说说话。今天过得怎么样？"},
        ]
        result = agent.plan_request("不好", "王奶奶", use_llm=False, conversation_context=context)
        self.assertEqual(result["intent"], "emotional_support")
        self.assertIn("确实不太顺心", result["response"])
        self.assertIn("慢慢说", result["response"])

    def test_short_negative_reply_without_emotion_invitation_is_not_assumed(self):
        context = [{"role": "assistant", "content": "明天共有 1 条待执行提醒任务：09:00 跑步。"}]
        result = agent.plan_request("不好", "王奶奶", use_llm=False, conversation_context=context)
        self.assertEqual(result["intent"], "general_chat")
        self.assertNotIn("情绪关怀问题", " ".join(result.get("trace", [])))

    def test_reminder_query_is_not_misclassified_as_emotion_followup(self):
        context = [{"role": "assistant", "content": "王奶奶，愿意和我说说今天发生了什么吗？"}]
        result = agent.plan_request("明天什么安排", "王奶奶", use_llm=False, conversation_context=context)
        self.assertEqual(result["intent"], "query_reminder")
        self.assertTrue(result["read_only"])

    def test_r4_safety_rule_has_priority_over_emotional_support(self):
        context = [{"role": "assistant", "content": "愿意和我说说吗？"}]
        result = agent.plan_request("我心情不好，我不想活了", "王奶奶", use_llm=True, conversation_context=context)
        self.assertEqual(result["risk"]["risk_level"], "R4")
        self.assertNotEqual(result["intent"], "emotional_support")

    def test_positive_or_declined_short_reply_gets_appropriate_response(self):
        context = [{"role": "assistant", "content": "今天过得怎么样？愿意和我说说吗？"}]
        improved = agent.plan_request("好多了", "王奶奶", conversation_context=context)
        declined = agent.plan_request("不想说", "王奶奶", conversation_context=context)
        self.assertIn("那就好一些了", improved["response"])
        self.assertIn("不想说也可以", declined["response"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
