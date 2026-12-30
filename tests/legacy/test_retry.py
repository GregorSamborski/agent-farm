import os
os.environ["TEST_DB"] = "sqlite://"
import time
from unittest import TestCase
from unittest.mock import patch
import httpx
import findings, monitors
from tests.legacy.test_findings import fake


def reply(data):
    return httpx.Response(200, request=httpx.Request("POST", "http://ollama"), json=data)


class RetryTests(TestCase):
    def run_item(self, steps, **options):
        spec = monitors.Spec(name="Demo", model="gpt-oss:20b", reviewer="gemma4:12b",
            review_thinking=True, prompt="Summarise", sources=["https://example.org/"],
            memory=True, **options)
        item = dict(title="Demo", url=spec.sources[0], feed=None,
                    text="Original source text.", fingerprint="demo")
        self.sent = []
        def call(url, **kw):
            self.sent.append(kw["json"])
            action = steps.pop(0)
            if action == "limit":
                return reply(dict(message=dict(content=""), done_reason="length", eval_count=4096))
            if action == "bad":
                return reply(dict(message=dict(content="{}")))
            if action == "404":
                return httpx.Response(404, request=httpx.Request("POST",url))
            return fake(url, **kw)
        with patch.object(findings.httpx, "post", side_effect=call):
            return findings.process(spec,[item],dict(errors=[]),lambda:None,time.monotonic(),findings.analyse)

    def test_retry_review_only(self):
        r=self.run_item(["ok","limit","ok"],analyst_limit=3072)
        self.assertEqual([x["think"] for x in self.sent],["low",True,False])
        self.assertEqual(self.sent[0]["options"]["num_predict"],3072)
        self.assertEqual(r["result"]["metrics"]["output"],4196)
        self.assertFalse(r["_cards"][0]["flag"])
        self.assertIn("4096",r["result"]["warnings"][0]["warning"])

    def test_keep_draft(self):
        r=self.run_item(["ok","bad","bad"], reviewer_limit=5120)
        card=r["_cards"][0]
        self.assertTrue(card["flag"] and card["review_failed"])
        self.assertEqual(card["summary"],"Independent summary")
        self.assertEqual(r["result"]["incomplete"],1)
        self.assertIn("Reviewer gemma4:12b",card["diagnostics"][-1])
        self.assertIn("supported",card["diagnostics"][-1])
        self.assertEqual(self.sent[-1]["options"]["num_predict"],5120)
        self.assertEqual(r["_remember"],["demo"])

    def test_no_retry(self):
        r=self.run_item(["bad"],retry_once=False)
        self.assertEqual(r["_remember"],[])
        self.assertIn("Analyst gpt-oss",r["result"]["errors"][0]["error"])

    def test_missing_model(self):
        self.assertEqual(self.run_item(["404"])["status"],"failed")

    def test_retry_analyst(self):
        r=self.run_item(["bad","ok","ok"])
        self.assertEqual(r["result"]["findings"],1)
        self.assertIn("Invalid JSON", r["_cards"][0]["diagnostics"][0])
