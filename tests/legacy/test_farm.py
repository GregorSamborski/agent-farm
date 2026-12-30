import os

os.environ["TEST_DB"] = "sqlite://"
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
import jobs
import api
from agents.offer import Offer, check


class Tests(TestCase):
    def setUp(self):
        db = jobs.s.create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        self.addCleanup(setattr, jobs, "engine", jobs.engine)
        self.addCleanup(setattr, api, "engine", api.engine)
        jobs.engine = api.engine = db
        jobs.meta.create_all(db)

    def test_fee(self):
        for text, value in [
            ("No activation fee.", 0),
            ("£25 per month.", None),
            ("No activation fee if eligible.", None),
        ]:
            obj = Offer(**dict.fromkeys(Offer.model_fields))
            self.assertEqual(check(obj, text)["activation_fee_pence"], value)

    def test_schema(self):
        with self.assertRaises(ValueError):
            Offer(**{**dict.fromkeys(Offer.model_fields), "monthly_price_pence": -1})

    def test_api(self):
        with TestClient(api.app) as client, patch.dict(
            jobs.agents, summary=lambda text: {"summary": text}
        ):
            self.assertEqual(
                client.post("/tasks", json=dict(agent="oops", text="x")).status_code,
                422,
            )
            key = client.post(
                "/tasks", json=dict(agent="summary", text="hello")
            ).json()["id"]
            with patch.object(jobs.execute, "delay", side_effect=jobs.execute.run):
                jobs.dispatch()
                jobs.execute.run(key)
            row = client.get("/tasks/" + key).json()
            self.assertEqual(
                (row["status"], row["attempts"], row["result"]),
                ("done", 1, {"summary": "hello"}),
            )
            self.assertEqual(len(client.get("/tasks").json()), 1)

    def test_recover(self):
        key = jobs.submit("summary", "hello")
        with jobs.engine.begin() as conn:
            conn.execute(
                jobs.tasks.update().values(status="running", due=0, attempts=1)
            )
        with patch.object(
            jobs.execute, "delay", side_effect=jobs.execute.run
        ), patch.dict(jobs.agents, summary=lambda text: {}):
            jobs.dispatch()
        with jobs.engine.connect() as conn:
            row = conn.execute(jobs.tasks.select()).first()
            self.assertEqual((row.status, row.attempts), ("done", 2))
