import os

os.environ["TEST_DB"] = "sqlite://"
import json, unittest, telecom, api, jobs, benchmark as b
from fastapi.testclient import TestClient
from unittest.mock import patch


class Suite(unittest.TestCase):
    def test_fence(self):
        target = {"a": 1, "b": False}
        grade = lambda a: telecom.grade(
            dict(answer=a, expected=target, status="mismatch")
        )
        g = grade(chr(96) * 3 + "json\n" + json.dumps(target) + "\n" + chr(96) * 3)
        self.assertFalse(g["format_ok"])
        self.assertTrue(g["data_ok"])
        self.assertEqual(grade('{"a":2,"b":false}')["correct"], 1)
        self.assertTrue(grade('{"a":2,"b":false}')["format_ok"])
        self.assertFalse(grade('{"a":true,"b":false}')["format_ok"])
        self.assertFalse(grade('{"a":1,"a":1,"b":false}')["data_ok"])

    def test_suite(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        expected = {p: x for _, p, x in telecom.HARD}

        def fake(model, prompt, think, out=None):
            if prompt in expected:
                self.assertEqual(out, telecom.schema(expected[prompt]))
            return dict(message=dict(content=json.dumps(expected.get(prompt, {}))))

        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), TestClient(api.app) as c, patch.object(
            b, "models", return_value={"local": "x"}
        ), patch.object(
            b, "call", side_effect=fake
        ):
            key = c.post(
                "/bench",
                json={
                    "models": ["local"],
                    "mode": "both",
                    "suite": "Telecom 2",
                    "enforce": True,
                },
            ).json()["id"]
            jobs.execute.run(key)
            r = c.get("/bench/results/" + key).json()["result"]
            self.assertEqual(r["completed"], 24)
            self.assertEqual([x["passed"] for x in r["rows"]], [12, 12])
