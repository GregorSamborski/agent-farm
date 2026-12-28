import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import external_models as provider
import recovery


class ExternalModels(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"FARM_EXTERNAL_MODELS": "demo, vendor/m, demo",
                                      "FARM_EXTERNAL_API_KEY": "test-key"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.args = dict(model="external:demo", messages=[dict(role="user", content="test")],
                         options=dict(num_predict=100), format={"type": "object"})

    @patch("external_models.httpx.post")
    def test_worker(self, post):
        post.return_value = httpx.Response(200, json={
            "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 25, "completion_tokens": 4}})
        state = {}
        b = SimpleNamespace(model=self.args["model"], workspace="demo")
        result = recovery.tracked_post(state, b, self.args, 15)
        result.raise_for_status()
        self.assertEqual(result.json()["message"]["content"], "{}")
        self.assertEqual(state["model_usage"][0]["input"], 25)
        self.assertEqual(post.call_args.args[0], "https://api.openai.com/v1/chat/completions")
        kwargs = post.call_args.kwargs
        self.assertFalse(kwargs["follow_redirects"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(kwargs["json"]["response_format"]["json_schema"]["schema"], self.args["format"])
        self.assertNotIn("test-key", str(result.request.headers))

    @patch("external_models.httpx.post")
    def test_custom(self, post):
        os.environ["FARM_EXTERNAL_BASE_URL"] = "https://example.org/api/v1/"
        self.args["messages"][0]["images"] = ["abcd"]
        post.return_value = httpx.Response(200, json={
            "choices": [{"message": {"content": None}, "finish_reason": "length"}]})
        self.assertEqual(provider.chat(self.args, 5).json()["done_reason"], "length")
        self.assertEqual(post.call_args.args[0], "https://example.org/api/v1/chat/completions")
        self.assertIn("images", self.args["messages"][0])
        self.assertEqual(post.call_args.kwargs["json"]["messages"][0]["content"][1]["type"], "image_url")

    @patch("external_models.httpx.post")
    def test_disabled(self, post):
        self.assertEqual(provider.models(), ["external:demo", "external:vendor/m"])
        for name, value in [("FARM_EXTERNAL_API_KEY", ""), ("FARM_EXTERNAL_MODELS", ""),
                            ("FARM_EXTERNAL_BASE_URL", "http://example.org"),
                            ("FARM_EXTERNAL_BASE_URL", "https://user@example.org")]:
            with patch.dict(os.environ, {name: value}), self.assertRaises(RuntimeError):
                provider.chat(self.args, 5)
        post.assert_not_called()

    @patch("external_models.httpx.post")
    def test_errors(self, post):
        for status in (200, 302, 401, 429, 500):
            post.return_value = httpx.Response(status, text="test-key")
            with self.assertRaises(RuntimeError) as error:
                provider.chat(self.args, 5)
            self.assertNotIn("test-key", str(error.exception))

    @patch("external_models.httpx.post")
    def test_google_isolated_from_custom_provider(self, post):
        os.environ.update(FARM_GEMINI_MODELS="demo, demo", FARM_GEMINI_API_KEY="google-only",
                          FARM_EXTERNAL_BASE_URL="https://example.org/v1")
        self.assertIn("gemini-api::demo", provider.models())
        self.assertTrue(provider.external("gemini-api::demo"))
        post.return_value = httpx.Response(200, json={
            "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]})
        for alias, host, token, limit in [
            ("gemini-api::demo", "https://generativelanguage.googleapis.com/v1beta/openai",
             "google-only", "max_tokens"),
            ("external:demo", "https://example.org/v1", "test-key", "max_completion_tokens")
        ]:
            provider.chat(dict(self.args, model=alias), 10)
            self.assertEqual(post.call_args.args[0], host + "/chat/completions")
            request = post.call_args.kwargs
            self.assertEqual(request["headers"]["Authorization"], "Bearer " + token)
            self.assertEqual(request["json"]["model"], "demo")
            self.assertEqual(request["json"][limit], 100)

    @patch("external_models.httpx.post")
    def test_no_google_fallback(self, post):
        os.environ["FARM_GEMINI_MODELS"] = "demo"
        for model in ["gemini-api::demo", "gemini-api::other"]:
            with self.assertRaises(RuntimeError):
                provider.chat(dict(self.args, model=model), 10)
        post.assert_not_called()
