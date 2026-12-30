import os

os.environ["TEST_DB"] = "sqlite://"
import unittest
from unittest.mock import patch
import api, browsing, findings, public_sources as ps, monitors
from fastapi.testclient import TestClient
from tests.legacy.test_findings import fake


class BrowserAgent(unittest.TestCase):
    def test_block(self):
        item = dict(
            feed="https://example.org/rss",
            url="https://example.org/item",
            text="Snippet",
        )
        with patch.object(
            ps, "fetch", side_effect=ValueError("HTTP 403 via Cloudflare")
        ), patch.object(browsing, "render") as render:
            mode, text, why = findings.document(item, "browser")
            self.assertEqual((mode, text), ("RSS only", "Snippet"))
            self.assertIn("403", why)
            render.assert_not_called()
        with self.assertRaises(ValueError):
            browsing.extract_page(
                item["url"], b"<title>Just a moment...</title>", "browser"
            )

    def test_automatic(self):
        raw = b"<main></main><script>1</script>"
        with patch.object(browsing, "render", return_value="Test") as render:
            self.assertEqual(
                browsing.extract_page("https://example.org/", raw, "auto")[0], "Browser"
            )
            self.assertEqual(
                browsing.extract_page(
                    "https://example.org/", b"<main>OK</main>", "auto"
                )[0],
                "HTML",
            )
            render.assert_called_once()

    def test_models(self):
        with patch.dict(os.environ, FARM_MODEL_KEY="test"):
            self.assertEqual(
                TestClient(api.app)
                .post("/inventory/delete", json={"name": "demo"})
                .status_code,
                403,
            )

    def test_review(self):
        spec = monitors.Spec(
            name="X",
            model="gpt-oss:20b",
            reviewer="gemma4:12b",
            review_thinking=True,
            prompt="Summarise",
            sources=["https://example.org/"],
        )
        with patch.object(findings.httpx, "post", side_effect=fake) as call:
            card = findings.analyse(
                spec,
                dict(
                    title="X",
                    url=spec.sources[0],
                    feed=None,
                    text="Original source text.",
                ),
                lambda: None,
                dict(input=0, output=0, generation_ns=0),
            )
            self.assertEqual(
                [x.kwargs["json"]["think"] for x in call.call_args_list], ["low", True]
            )
            self.assertEqual(card["reviewer"], "gemma4:12b")
            self.assertEqual(
                call.call_args_list[-1].kwargs["json"]["model"], card["reviewer"]
            )
