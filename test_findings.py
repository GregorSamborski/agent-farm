import os

os.environ["TEST_DB"] = "sqlite://"
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import jobs, api, findings, public_sources, httpx
import json

FEED = (
    b"<rss><channel>"
    + b"".join(
        b"<item><title>"
        + x
        + b"</title><link>https://example.org/"
        + x
        + b"</link><description>Short description.</description></item>"
        for x in [b"First", b"Second"]
    )
    + b"</channel></rss>"
)


def fetch(url, deadline):
    if url.endswith("/feed"):
        return url, FEED
    if url.endswith("Second"):
        raise TimeoutError()
    return url, b"<article>" + b"Original source text. " * 15 + b"</article>"


def fake(url, **kwargs):
    schema = kwargs["json"]["format"]["title"]
    msg = kwargs["json"]["messages"][-1]["content"]
    if schema == "Draft":
        data = dict(
            summary="Independent summary",
            angle="A possible angle",
            score=9 if "Second" in msg else 4,
        )
    else:
        data = dict(
            supported=True, note="Check figures", evidence="Original source text."
        )
    return httpx.Response(
        200,
        request=httpx.Request("POST", url),
        json={
            "message": {"content": json.dumps(data)},
            "eval_count": 50,
            "prompt_eval_count": 100,
            "eval_duration": 1000000000,
        },
    )


def prepare(c):
    key = c.post(
        "/monitors",
        json=dict(
            name="Example", prompt="Report", sources=["https://example.org/feed"]
        ),
    ).json()["id"]

    def run():
        c.post("/monitors/" + key + "/run")
        with patch.object(
            jobs.execute, "delay", side_effect=jobs.execute.run
        ), patch.object(public_sources, "fetch", side_effect=fetch), patch.object(
            findings.httpx, "post", side_effect=fake
        ) as llm:
            jobs.dispatch()
            return llm.call_count

    return key, run


class Findings(TestCase):
    def test_pipeline(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c:
            key, run = prepare(c)
            self.assertEqual(run(), 4)
            items = c.get("/findings").json()
            self.assertEqual([x["score"] for x in items], [9, 4])
            a, b = [x["payload"] for x in items]
            self.assertEqual(
                (a["mode"], a["flag"], a["evidence"]), ("RSS only", True, "")
            )
            self.assertEqual((b["mode"], b["flag"]), ("Article", False))
            stats = c.get("/monitors/" + key + "/runs").json()[0]["result"]["metrics"]
            self.assertEqual(stats["output"], 200)
            self.assertEqual(run(), 0)
            self.assertEqual(
                c.post("/findings/" + items[0]["id"] + "/saved").status_code, 200
            )
            self.assertEqual(len(c.get("/findings?state=saved&minimum=8").json()), 1)
            c.post("/monitors/" + key + "/delete")
            self.assertEqual(c.get("/findings").json(), [])

    def test_markdown(self):
        html = findings.markdown(
            "**News** <script>alert(1)</script> ![x](https://example.org/a)"
        )
        self.assertIn("<strong>News</strong>", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("<img", html)

    def test_duplicate(self):
        with patch.object(public_sources, "fetch", side_effect=fetch):
            items, _, _ = public_sources.collect(["https://example.org/feed"] * 2, [])
            self.assertEqual(len(items), 2)
