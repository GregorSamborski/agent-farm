import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import external_models as provider
import recovery


class ExternalModels(unittest.TestCase):
    def setUp(self):
        # Provider transport fixtures use only environment IDs. Catalog tests use SQLite.
        saved = patch.object(provider, "saved_models", return_value=[])
        saved.start()
        self.addCleanup(saved.stop)
        env = patch.dict(os.environ, {"FARM_EXTERNAL_MODELS": "demo, vendor/m, demo",
                                      "FARM_EXTERNAL_API_KEY": "test-key"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.args = dict(model="external:demo", messages=[dict(role="user", content="test")],
                         options=dict(num_predict=100), format={"type": "object"})

    @patch("external_models.httpx.post")
    def test_non_text_gemini_is_not_selectable_or_called(self, post):
        tts=provider.GEMINI+"gemini-3.8-flash-lite-tts"
        text=provider.GEMINI+"gemini-flash"
        os.environ["FARM_GEMINI_MODELS"]="gemini-3.8-flash-lite-tts,gemini-flash"
        with patch.object(provider,"saved_models",return_value=[tts]):
            self.assertNotIn(tts,provider.models())
            self.assertIn(text,provider.models())
            with self.assertRaises(provider.ProviderFailure):
                provider.chat(dict(self.args,model=tts),5)
        import delegation
        import farm_team
        cfg=SimpleNamespace(manager=tts,zero_budget=False,fallbacks={})
        self.assertEqual(delegation.available(cfg,{},[tts,text]),[text])
        with self.assertRaisesRegex(ValueError,"text-generation"):
            farm_team.validate(cfg,[tts,text])
        post.assert_not_called()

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

    @patch("external_models.httpx.post")
    def test_zero_budget_worker_blocks_before_network(self, post):
        os.environ.update(FARM_FREEAI_MODELS="auto-coding", FARM_FREEAI_API_KEY="balance",
                          FARM_GEMINI_MODELS="demo", FARM_GEMINI_API_KEY="google")
        self.assertEqual(provider.models(True), [])
        for name in provider.models() + ["openrouter::paid", provider.FREE]:
            b = SimpleNamespace(model=name, workspace="", zero_budget=True)
            with self.assertRaises(RuntimeError):
                recovery.tracked_post(None, b, dict(self.args, model=name), 10)
        os.environ["FARM_ZERO_BUDGET"] = "1"
        self.assertEqual(provider.models(), [])
        with self.assertRaises(RuntimeError):
            provider.chat(self.args, 10)
        post.assert_not_called()

    @patch("external_models.httpx.post")
    def test_router_only_and_no_paid_retry(self, post):
        os.environ.update(FARM_OPENROUTER_FREE="1", FARM_OPENROUTER_API_KEY="router",
                          FARM_EXTERNAL_BASE_URL="https://example.org", FARM_ZERO_BUDGET="true")
        self.assertEqual(provider.models(), [provider.FREE])
        post.return_value = httpx.Response(429)
        with self.assertRaisesRegex(RuntimeError, "429"):
            provider.chat(dict(self.args, model=provider.FREE), 10)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], "https://openrouter.ai/api/v1/chat/completions")
        kwargs = post.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer router")
        self.assertEqual(kwargs["json"]["model"], "openrouter/free")
        self.assertEqual(kwargs["json"]["provider"]["max_price"]["completion"], 0)

    @patch("external_models.httpx.post")
    def test_freeai_balance_route(self, post):
        os.environ.update(FARM_FREEAI_MODELS="auto-coding", FARM_FREEAI_API_KEY="balance")
        post.return_value = httpx.Response(200, json={
            "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]})
        provider.chat(dict(self.args, model="free-ai::auto-coding"), 10)
        self.assertEqual(post.call_args.args[0], "https://api.free.ai/v1/chat/completions")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer balance")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "auto-coding")

    @patch("external_models.httpx.post")
    def test_claude_messages(self, post):
        os.environ.update(FARM_CLAUDE_MODELS="demo", FARM_CLAUDE_API_KEY="anthropic-only",
                          FARM_EXTERNAL_BASE_URL="https://example.org")
        args = dict(self.args, model="claude-api::demo", messages=[
            dict(role="system", content="rules"), dict(role="user", content="brief", images=["abcd"])])
        self.assertIn(args["model"], provider.models())
        self.assertTrue(provider.external(args["model"]))
        post.return_value = httpx.Response(200, json={
            "stop_reason": "tool_use", "content": [{"type": "tool_use", "name": "farm_reply",
                                                     "input": {"ok": True}}],
            "usage": {"input_tokens": 25, "output_tokens": 7}})
        result = provider.chat(args, 15).json()
        self.assertEqual(result["message"]["content"], '{"ok": true}')
        self.assertEqual((result["prompt_eval_count"], result["eval_count"]), (25, 7))
        self.assertEqual(post.call_args.args[0], "https://api.anthropic.com/v1/messages")
        kwargs = post.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer anthropic-only")
        self.assertIn("anthropic-version", kwargs["headers"])
        body = kwargs["json"]
        self.assertEqual(body["model"], "demo")
        self.assertEqual(body["system"], "rules")
        self.assertEqual(len(body["messages"]), 1)
        self.assertEqual(body["messages"][0]["content"][1]["source"]["data"], "abcd")
        self.assertEqual(body["tools"][0]["input_schema"], args["format"])
        self.assertNotIn("response_format", body)
        self.assertNotIn("anthropic-only", str(body))

    @patch("external_models.httpx.post")
    def test_claude_limits_and_text(self, post):
        os.environ.update(FARM_CLAUDE_MODELS="demo", FARM_CLAUDE_API_KEY="claude")
        args = dict(self.args, model="claude-api::demo")
        post.return_value = httpx.Response(200, json={"stop_reason": "max_tokens"})
        self.assertEqual(provider.chat(args, 5).json()["done_reason"], "length")
        post.return_value = httpx.Response(200, json={"stop_reason": "end_turn",
            "content": [{"type": "text", "text": "OK"}]})
        with self.assertRaises(RuntimeError):
            provider.chat(args, 5)
        del args["format"]
        self.assertEqual(provider.chat(args, 5).json()["message"]["content"], "OK")

    @patch("external_models.httpx.post")
    def test_claude_budget_and_key(self, post):
        os.environ.update(FARM_CLAUDE_MODELS="demo")
        args = dict(self.args, model="claude-api::demo")
        with self.assertRaisesRegex(RuntimeError, "FARM_CLAUDE_API_KEY"):
            provider.chat(args, 5)
        os.environ["FARM_CLAUDE_API_KEY"] = "claude"
        with self.assertRaisesRegex(RuntimeError, "Zero Budget"):
            provider.chat(args, 5, zero=True)
        os.environ["FARM_ZERO_BUDGET"] = "1"
        self.assertNotIn(args["model"], provider.models())
        with self.assertRaisesRegex(RuntimeError, "Zero Budget"):
            provider.chat(args, 5)
        post.assert_not_called()
