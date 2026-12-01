import json
import os
import unittest
from unittest import mock

import app as app_module
import assistant
from ratelimit import DailyCap

KEY = "sk-test-SECRET-12345"
LIVE_ENV = {"AI_PROVIDER": "anthropic", "AI_API_KEY": KEY, "AI_MODEL": "test-model"}
OK = {"content": [{"type": "text", "text": "Model says hello."}]}


class ChatRouteTests(unittest.TestCase):
    def setUp(self):
        app_module.chat_limiter.reset()
        app_module.ai_daily_cap = DailyCap(100)
        self.client = app_module.app.test_client()
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for name in ("AI_PROVIDER", "AI_API_KEY", "AI_MODEL", "ALLOWED_ORIGINS"):
            os.environ.pop(name, None)

    def tearDown(self):
        self._env.stop()

    def chat(self, body=None, **kwargs):
        body = {"message": "What schemes help farmers?"} if body is None else body
        return self.client.post("/api/chat", json=body, **kwargs)

    def test_demo_mode_by_default_and_labelled(self):
        r = self.chat()
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(data["mode"], "demo")
        self.assertIn("PM-KISAN", data["reply"])
        self.assertIn("official website", data["disclaimer"])
        self.assertEqual(self.client.get("/api/chat/status").get_json(),
                         {"mode": "demo", "configured": False})

    def test_status_with_key_does_not_leak_it(self):
        with mock.patch.dict(os.environ, LIVE_ENV):
            r = self.client.get("/api/chat/status")
        self.assertEqual(r.get_json(), {"mode": "live", "configured": True})
        self.assertNotIn(KEY, r.get_data(as_text=True))

    def test_live_reply_via_fake_provider(self):
        with mock.patch.dict(os.environ, LIVE_ENV), \
                mock.patch.object(assistant, "http_post_json", return_value=OK) as post:
            r = self.chat()
        data = r.get_json()
        self.assertEqual((data["mode"], data["provider"]), ("live", "anthropic"))
        self.assertEqual(data["reply"], "Model says hello.")
        self.assertEqual(post.call_args[0][1]["x-api-key"], KEY)   # sent upstream only
        self.assertNotIn(KEY, r.get_data(as_text=True))

    def test_provider_down_is_a_labelled_fallback(self):
        err = assistant.ProviderError("The AI service could not be reached.")
        with mock.patch.dict(os.environ, LIVE_ENV), \
                mock.patch.object(assistant, "http_post_json", side_effect=err):
            data = self.chat().get_json()
        self.assertEqual(data["mode"], "fallback")
        self.assertIn("could not be reached", data["notice"])

    def test_daily_cap_applies_to_live_calls_only(self):
        app_module.ai_daily_cap = DailyCap(1)
        with mock.patch.dict(os.environ, LIVE_ENV), \
                mock.patch.object(assistant, "http_post_json", return_value=OK):
            first = self.chat().get_json()
            second = self.chat().get_json()
        self.assertEqual((first["mode"], second["mode"]), ("live", "fallback"))
        self.assertIn("daily limit", second["notice"])

    def test_bad_requests(self):
        self.assertEqual(self.client.post("/api/chat", data="hi").status_code, 415)
        self.assertEqual(self.client.post("/api/chat", data="{}",
                                          content_type="text/plain").status_code, 415)
        self.assertEqual(self.chat({"message": ""}).status_code, 400)
        self.assertEqual(self.chat({"message": "x" * 601}).status_code, 400)
        self.assertEqual(self.chat({"message": "hi", "lang": "xx"}).status_code, 400)
        self.assertEqual(self.client.post("/api/chat", data="not json",
                                          content_type="application/json").status_code, 400)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get("/api/chat").status_code, 405)

    def test_cross_site_requests_are_rejected(self):
        r = self.chat(headers={"Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.chat(headers={"Origin": "http://localhost"}).status_code, 200)
        with mock.patch.dict(os.environ, {"ALLOWED_ORIGINS": "https://friend.example"}):
            self.assertEqual(self.chat(headers={"Origin": "https://friend.example"}).status_code, 200)

    def test_rate_limit_per_client(self):
        codes = [self.chat().status_code for _ in range(9)]
        self.assertEqual(codes[:8], [200] * 8)
        self.assertEqual(codes[8], 429)
        blocked = self.chat()
        self.assertIn("Retry-After", blocked.headers)
        self.assertGreaterEqual(int(blocked.headers["Retry-After"]), 1)
        other = self.chat(environ_overrides={"REMOTE_ADDR": "9.9.9.9"})
        self.assertEqual(other.status_code, 200)

    def test_oversized_body_is_rejected_as_json(self):
        r = self.client.post("/api/chat", data="x" * (70 * 1024),
                             content_type="application/json")
        self.assertEqual(r.status_code, 413)
        self.assertIn("error", r.get_json())

    def test_questions_are_not_logged(self):
        secret_question = "my secret question about farmers 9876"
        with self.assertLogs("app", level="INFO") as logs:
            self.chat({"message": secret_question})
        text = "\n".join(logs.output)
        self.assertIn("chat mode=demo", text)
        self.assertNotIn("9876", text)
        self.assertNotIn("secret", text)

    def test_reply_is_plain_text_json(self):
        r = self.chat({"message": "<script>alert(1)</script> farmer"})
        self.assertEqual(r.mimetype, "application/json")


if __name__ == "__main__":
    unittest.main()
