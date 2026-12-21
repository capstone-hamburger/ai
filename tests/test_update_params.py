"""update_params.py 시험: Gemini 호출·재시도·fallback. 실제 API는 부르지 않고 urlopen을 가짜로 바꾼다.

사용: python -m unittest discover tests
"""
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import call_llm  # noqa: E402
import update_params  # noqa: E402

CFG = {**call_llm.load_llm_config(), "retries": 1, "retry_wait_sec": 0}
GOOD = json.dumps({"params": [{"bot": "AGGRESSIVE_BUYER", "stock": "브이스톡", "midPrice": 10500,
                               "priceStep": 10, "ratePerMinute": 4.0, "reason": "시험"}]}, ensure_ascii=False)


def gemini_reply(text):
    """urlopen이 돌려주는 응답 본문 모양."""
    body = {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
            "usageMetadata": {"totalTokenCount": 123}}
    return io.BytesIO(json.dumps(body, ensure_ascii=False).encode("utf-8"))


def http_error(code):
    return urllib.error.HTTPError("url", code, "err", {}, io.BytesIO(b'{"error": "x"}'))


class CallWithRetryTest(unittest.TestCase):
    def run_with(self, *effects):
        with mock.patch("call_llm.urllib.request.urlopen", side_effect=list(effects)) as m:
            text, rec = update_params.call_with_retry("프롬프트", CFG, "test-key")
        return text, rec, m

    def test_success_first_try(self):
        text, rec, m = self.run_with(gemini_reply(GOOD))
        self.assertEqual(text, GOOD)
        self.assertEqual(rec["attempts"], 1)
        self.assertEqual(rec["usage"], {"totalTokenCount": 123})
        req = m.call_args[0][0]
        self.assertEqual(req.get_header("X-goog-api-key"), "test-key")
        self.assertIn(CFG["model"], req.full_url)

    def test_retry_after_rate_limit(self):
        text, rec, _ = self.run_with(http_error(429), gemini_reply(GOOD))
        self.assertEqual(text, GOOD)
        self.assertEqual(rec["attempts"], 2)

    def test_retry_after_non_json(self):
        text, rec, _ = self.run_with(gemini_reply("죄송합니다"), gemini_reply(GOOD))
        self.assertEqual(text, GOOD)
        self.assertEqual(rec["errors"], ["응답이 형식에 맞는 JSON이 아님"])

    def test_bad_key_is_not_retried(self):
        text, rec, m = self.run_with(http_error(403), gemini_reply(GOOD))
        self.assertEqual(text, "")
        self.assertEqual(rec["attempts"], 1)
        self.assertEqual(m.call_count, 1)

    def test_all_failures_give_fallback(self):
        market = update_params.load_market()
        inp = Path(__file__).resolve().parent.parent / "data/examples/segment_input_2027-07-23_1100.json"
        data, date, start, end = update_params.load_segment(inp, market)
        schedule = update_params.load_schedule(date)
        text, _, _ = self.run_with(http_error(500), http_error(503))
        result = update_params.build(data, date, start, end, market, schedule, text)
        self.assertEqual(result["source"], "fallback")
        self.assertEqual(len(result["bot_parameters"]), 6)


if __name__ == "__main__":
    unittest.main()
