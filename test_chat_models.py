import os

os.environ["TEST_DB"] = "sqlite://"
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
import jobs, api, cockpit, httpx


def fake_chat(url, **kw):
    return httpx.Response(
        200,
        request=httpx.Request("POST", url),
        json={"message": {"content": "Czesc " + kw["json"]["model"]}},
    )


class ChatModels(unittest.TestCase):
    def test_change_model(self):
        db = jobs.s.create_engine(
            "sqlite://",
            poolclass=jobs.s.pool.StaticPool,
            connect_args={"check_same_thread": False},
        )
        names = ["qwen3:8b", "gpt-oss:20b"]
        with patch.object(jobs, "engine", db), patch.object(
            api, "engine", db
        ), patch.object(cockpit, "engine", db), TestClient(api.app) as c, patch.object(
            cockpit, "installed_models", return_value=names
        ), patch.object(
            cockpit.httpx, "post", side_effect=fake_chat
        ) as post:
            self.assertEqual(c.get("/chat/models").json()["models"], names)
            first = c.post("/chat", json={"text": "first", "model": names[0]}).json()
            key = first["thread"]
            c.post(
                "/chat", json={"text": "second", "model": names[1], "thread": key}
            ).raise_for_status()
            sent = post.call_args.kwargs["json"]
            self.assertEqual(sent["model"], names[1])
            self.assertEqual(sent["think"], "low")
            self.assertEqual(sent["messages"][-2]["content"], first["answer"])
            self.assertEqual(
                [x["model"] for x in c.get("/threads/" + key).json()], names
            )
            self.assertEqual(
                c.post(
                    "/chat", json={"text": "third", "model": "unavailable"}
                ).status_code,
                422,
            )
            self.assertEqual(post.call_count, 2)
            self.assertEqual(
                c.post("/chat", json={"text": "legacy"}).json()["model"], cockpit.MODEL
            )
