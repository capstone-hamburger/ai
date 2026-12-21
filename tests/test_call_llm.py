"""call_llm.py 시험: Gemini 응답에서 문장 꺼내기. 실제 API는 부르지 않는다.

사용: python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import call_llm  # noqa: E402


def gemini_reply(text, thought=None):
    """generateContent 응답 모양의 dict."""
    parts = ([{"text": thought, "thought": True}] if thought else []) + [{"text": text}]
    return {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}],
            "usageMetadata": {"totalTokenCount": 123}}


class ExtractTextTest(unittest.TestCase):
    def test_thought_parts_are_dropped(self):
        self.assertEqual(call_llm.extract_text(gemini_reply('{"params": []}', thought="생각 중")),
                         '{"params": []}')

    def test_blocked_prompt_raises(self):
        with self.assertRaises(call_llm.LlmCallError):
            call_llm.extract_text({"promptFeedback": {"blockReason": "SAFETY"}})

    def test_empty_text_raises(self):
        with self.assertRaises(call_llm.LlmCallError):
            call_llm.extract_text(gemini_reply(""))


if __name__ == "__main__":
    unittest.main()
