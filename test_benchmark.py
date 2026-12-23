import os

os.environ["TEST_DB"] = "sqlite://"
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
import jobs, api, benchmark as b, json


def fake(model, prompt, think):
    answers = {p: x for _, p, x in b.CASES}
    answer = answers.get(prompt, {"ready": True})
    if model == "bad" and prompt in answers:
        answer = {}
    return {
        "message": {"content": json.dumps(answer)},
        "eval_count": 50,
        "eval_duration": 1000000000,
    }


class Bench(TestCase):
    def test_strict(self):
        for x in ('{"a":1,"a":1}', '{"a":true}', '{"a":1.0}', '{"a":1,"b":2}', "bad"):
            self.assertNotEqual(b.score(x, {"a": 1}), "pass")

    def test_run(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c, patch.object(
            b, "models", return_value={"good": "1", "bad": "2"}
        ), patch.object(
            b, "call", side_effect=fake
        ), patch.object(
            b, "sensor", return_value=(6, 50)
        ):
            self.assertEqual(
                c.post("/bench", json={"models": ["other"]}).status_code, 422
            )
            key = c.post("/bench", json={"models": ["good", "bad"]}).json()["id"]
            self.assertEqual(
                c.post("/bench", json={"models": ["bad"]}).status_code, 409
            )
            jobs.execute.run(key)
            rows = c.get("/tasks/" + key).json()["result"]["rows"]
            self.assertEqual([x["passed"] for x in rows], [10, 0])
            self.assertEqual(rows[0]["rate"], 50)
            self.assertEqual(rows[0]["peak_w"], 50)
            with patch.object(b, "call", side_effect=TimeoutError):
                key = c.post("/bench", json={"models": ["good"]}).json()["id"]
                jobs.execute.run(key)
                self.assertEqual(c.get("/tasks/" + key).json()["status"], "failed")

    def test_comparison(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c, patch.object(
            b, "models", return_value={"qwen": "1", "gpt-oss:20b": "2"}
        ), patch.object(
            b, "call", side_effect=fake
        ), patch.object(
            b, "sensor", return_value=(6, 50)
        ):
            for mode, expected in [
                ("off", [False, "low"]),
                ("on", [True, "high"]),
                ("both", [False, True, "low", "high"]),
            ]:
                key = c.post(
                    "/bench", json={"models": ["qwen", "gpt-oss:20b"], "mode": mode}
                ).json()["id"]
                jobs.execute.run(key)
                r = c.get("/tasks/" + key).json()["result"]
                self.assertEqual([x["think"] for x in r["rows"]], expected)
                self.assertEqual(r["completed"], 10 * len(expected))
                self.assertEqual(r["total"], r["completed"])
