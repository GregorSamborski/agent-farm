"""Regression coverage for an Ollama failure while choosing a workspace tool."""
from contextvars import ContextVar
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

import httpx
import agent_tools
import recovery


class OllamaRecovery(unittest.TestCase):
    def setUp(self):
        self.state = {"log": [], "started": 100}
        self.writer = SimpleNamespace(workspace="sample", autonomy=True, model="gpt-oss:20b",
                                      minutes=60, tool_rounds=3)
        self.d = SimpleNamespace(call_state=ContextVar("state", default=self.state))
        modules = patch.dict(sys.modules, developer=self.d, workspace_build=SimpleNamespace())
        modules.start()
        self.addCleanup(modules.stop)
        self.req = httpx.Request("POST", "http://ollama:11434/api/chat")
        self.failure = httpx.Response(500, request=self.req)
        self.args = {"model": self.writer.model}
        clock = patch.object(recovery, "time")
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.time.return_value = 435

    def test_transient(self):
        ok = httpx.Response(200, request=self.req)
        with patch.object(recovery, "tracked_post", side_effect=[self.failure, ok]) as post:
            self.assertIs(recovery.request(self.writer, self.args, 800), ok)
            self.assertEqual(post.call_count, 2)
            self.clock.sleep.assert_called_once_with(1)

    def test_recheck_deadline(self):
        self.clock.time.side_effect = [3699, 3700]
        with patch.object(recovery, "tracked_post", return_value=self.failure) as post:
            with self.assertRaises(TimeoutError):
                recovery.request(self.writer, self.args, 800)
            post.assert_called_once_with(self.state, self.writer, self.args, 1)

    def test_limits(self):
        for model, autonomy, code in [("external:demo", True, 500), ("local", False, 500),
                                      ("local", True, 400)]:
            self.writer.autonomy = autonomy
            response = httpx.Response(code, request=self.req)
            with patch.object(recovery, "tracked_post", return_value=response) as post:
                self.assertIs(recovery.request(self.writer, {"model": model}, 800), response)
                self.assertEqual(post.call_count, 1)

    def test_optional_tool_with_and_without_reads(self):
        def generate(writer, msg, payload, plan):
            self.assertEqual(plan, "ws_tool")
            recovery.request(writer, self.args, 800).raise_for_status()
        self.d.generate = generate
        def explore(reads):
            agent_tools.explore(None, self.writer, {"tree": {"paths": ["a.js"]}},
                                reads, self.state, lambda *args: None, 1)
        with patch.object(recovery, "tracked_post", return_value=self.failure) as post:
            reads = [{"path": "a.js", "text": "const a = 1"}]
            explore(reads)
            self.assertEqual(post.call_count, 2)
            self.assertIn("skipping optional", self.state["log"][-1])
            self.assertEqual(len(reads), 1)
            with self.assertRaises(httpx.HTTPStatusError):
                explore([])
            self.assertEqual(post.call_count, 4)
