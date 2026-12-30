import os

os.environ["TEST_DB"] = "sqlite://"
from unittest import TestCase
from unittest.mock import patch
import sqlalchemy as s
import api, jobs, monitors as m, public_sources as ps
from fastapi.testclient import TestClient


class MonitorTests(TestCase):
    def setUp(self):
        db = s.create_engine(
            "sqlite://",
            poolclass=s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        for mod in (jobs, api):
            self.addCleanup(setattr, mod, "engine", mod.engine)
            mod.engine = db
        self.client = TestClient(api.app)
        m.meta.create_all(db)
        self.body = {
            "name": "News",
            "sources": ["https://example.org/rss"],
            "prompt": "Summarise",
        }
        self.url = (
            "/monitors/" + self.client.post("/monitors", json=self.body).json()["id"]
        )

    def test_schedule(self):
        cli = self.client
        m.tick()
        self.assertEqual(cli.get(self.url + "/runs").json(), [])
        cli.post(self.url + "/start")
        m.tick()
        m.tick()
        self.assertEqual(cli.post(self.url + "/run").status_code, 409)
        sample = b"<rss><channel><item><title>X</title><link>https://example.org/x</link></item></channel></rss>"
        with patch.object(
            ps, "fetch", return_value=("https://example.org/rss", sample)
        ), patch.object(
            m,
            "analyse",
            return_value=dict(
                score=7, title="X", summary="OK", mode="Article", flag=False
            ),
        ) as llm, patch.object(
            jobs.execute, "delay", side_effect=jobs.execute.run
        ):
            jobs.dispatch()
            self.assertEqual(cli.get("/monitors").json()[0]["known"], 1)
            cli.post(self.url + "/pause")
            cli.post(self.url + "/run")
            jobs.dispatch()
            self.assertEqual(llm.call_count, 1)
            self.assertEqual(
                sorted(x["result"]["new"] for x in cli.get(self.url + "/runs").json()),
                [0, 1],
            )
        cli.post(self.url + "/clone")
        self.assertEqual(len(cli.get("/monitors").json()), 2)
        cli.post(self.url + "/delete")
        self.assertEqual(len(cli.get("/monitors").json()), 1)

    def test_sources(self):
        self.assertEqual(ps.clean("<main>Hello<script>evil</script></main>"), "Hello")
        self.assertEqual(
            list(
                ps.extract(
                    "https://example.org",
                    b'<feed><entry><title>A</title><link href="/a"/></entry></feed>',
                )
            )[0][1],
            "https://example.org/a",
        )
        with self.assertRaises(ValueError):
            ps.fetch("http://127.0.0.1", 1)
        with self.assertRaises(ValueError):
            ps.parse_url("file:///etc/hosts")

    def test_failed_source(self):
        self.client.post(self.url + "/run")
        with patch.object(ps, "fetch", side_effect=TimeoutError), patch.object(
            jobs.execute, "delay", side_effect=jobs.execute.run
        ):
            jobs.dispatch()
        self.assertEqual(
            self.client.get(self.url + "/runs").json()[0]["status"], "failed"
        )
        self.assertEqual(self.client.get("/monitors").json()[0]["known"], 0)
