"""Transient viewer wiring: no real model, Redis server or Chromium needed."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import httpx
from redis.exceptions import ConnectionError
import developer as d
import live_view as live
import recovery


class RedisMemory:
    def __init__(self):
        self.data={}
        self.ttl={}
    def set(self,key,value,ex):
        self.data[key]=value
        self.ttl[key]=ex
        return True
    def get(self,key):
        return self.data.get(key)
    def expire(self,key,ttl):
        if key not in self.data:return False
        self.ttl[key]=ttl
        return True
    def delete(self,*keys):
        for key in keys:self.data.pop(key,None)


class LiveView(unittest.TestCase):
    def setUp(self):
        self.db=RedisMemory()
        p=patch.object(live,"store",return_value=self.db)
        p.start()
        self.addCleanup(p.stop)
        self.job=("job",2)
        token=d.call_job.set(self.job)
        self.addCleanup(d.call_job.reset,token)
        self.state=dict(log=[],activity=dict(role="QA",actor="qa-model",label="Checking candidate"))
        token=d.call_state.set(self.state)
        self.addCleanup(d.call_state.reset,token)
        self.b=d.Brief(name="test",prompt="Build counter",workspace="demo",model="qa-model")
        self.request=httpx.Request("POST","http://test")

    def snapshot(self):
        return live.snapshot(self.job)

    def test_opt_in_and_stream_uses_identical_final_response(self):
        chunks=[dict(message=dict(thinking="PRIVATE-THINKING")),
                dict(message=dict(content='{"edit":')),
                dict(message=dict(content='"Hello"}'),done=True,done_reason="stop",
                     eval_count=8,eval_duration=2_000_000_000)]
        with patch("farm_live.connect",return_value=None),patch.object(httpx,"post",
                return_value=httpx.Response(200,request=self.request,json=chunks[-1])) as post:
            recovery.tracked_post(self.state,self.b,dict(model=self.b.model,stream=False),10)
            post.assert_called_once()
            self.assertIsNone(self.snapshot()["output"])
        self.assertTrue(live.watch(self.job,True))
        observed=[]
        def lines():
            for chunk in chunks:
                observed.append(self.snapshot()["output"])
                yield json.dumps(chunk)
        resp=Mock(is_success=True,status_code=200,request=self.request)
        resp.iter_lines.side_effect=lines
        with patch("farm_live.connect",return_value=None),patch.object(httpx,"stream") as stream:
            stream.return_value.__enter__.return_value=resp
            result=recovery.tracked_post(self.state,self.b,dict(model=self.b.model,stream=False),10)
        self.assertTrue(stream.call_args.kwargs["json"]["stream"])
        self.assertEqual(result.json()["message"]["content"],'{"edit":"Hello"}')
        row=self.snapshot()["output"]
        self.assertEqual(row["text"],result.json()["message"]["content"])
        self.assertEqual(row["tokens_per_second"],4)
        self.assertEqual(row["phase"],"received")
        self.assertEqual(observed[0]["phase"],"waiting")
        self.assertEqual(observed[2]["text"],'{"edit":')
        self.assertNotIn("PRIVATE-THINKING",json.dumps(self.db.data))
        self.assertNotIn('{"edit":',json.dumps(self.state))
        self.assertEqual(self.db.ttl[live.key(self.job,"output")],live.OUTPUT_TTL)
        self.assertIsNone(live.snapshot(("job",3))["output"])

    def test_waiting_clock_renewal_and_previous_response(self):
        live.watch(self.job,True)
        view=live.observer(self.b,self.state,True)
        with patch.object(live.time,"time",return_value=view.row["started_at"]+60):
            self.assertEqual(self.snapshot()["output"]["elapsed"],60)
            live.watch(self.job,True)
            self.assertEqual(self.db.ttl[live.key(self.job,"output")],live.OUTPUT_TTL)
        answer=httpx.Response(200,request=self.request,json=dict(message=dict(content="previous code")))
        view.complete(answer)
        next_view=live.observer(self.b,self.state,True)
        self.assertEqual(self.snapshot()["output"]["phase"],"waiting")
        self.assertEqual(self.snapshot()["last"]["text"],"previous code")
        next_view.chunk("next code")
        self.assertEqual(self.snapshot()["output"]["text"],"next code")
        self.assertIsNone(live.snapshot(("another",2))["last"])
        live.watch(self.job,False)
        self.assertIsNone(self.snapshot()["last"])
        self.assertIsNone(self.snapshot()["output"])

    def test_bounded_and_revoked_watcher(self):
        live.watch(self.job,True)
        view=live.observer(self.b,self.state,True)
        view.chunk("a"*(live.MAX_TEXT+17))
        view.publish(force=True)
        self.assertEqual(self.snapshot()["output"]["chars"],live.MAX_TEXT+17)
        self.assertEqual(len(self.snapshot()["output"]["text"]),live.MAX_TEXT)
        live.watch(self.job,False)
        live.watch(self.job,True)
        view.chunk("old request")
        view.publish(force=True)
        self.assertIsNone(self.snapshot()["output"])
        self.assertTrue(view.closed)

    def test_non_streaming_remote_and_parallel_trials(self):
        live.watch(self.job,True)
        self.state["parallel_trial"]=True
        self.assertIsNone(live.observer(self.b,self.state,True))
        self.state.pop("parallel_trial")
        answer=httpx.Response(200,request=self.request,json=dict(message=dict(content="Remote reply",thinking="hidden")))
        with patch("external_models.external",return_value=True),patch("external_models.chat",return_value=answer) as remote,patch.object(httpx,"stream") as stream:
            actual=recovery.tracked_post(self.state,self.b,dict(model=self.b.model),10)
        self.assertIs(actual,answer)
        remote.assert_called_once()
        stream.assert_not_called()
        self.assertFalse(self.snapshot()["output"]["streamed"])
        self.assertEqual(self.snapshot()["output"]["text"],"Remote reply")

    def test_incomplete_stream_is_not_a_valid_answer(self):
        live.watch(self.job,True)
        partial=httpx.Response(200,request=self.request,text=json.dumps(dict(message=dict(content="partial"))))
        with patch("farm_live.connect",return_value=None),patch.object(httpx,"stream") as stream:
            stream.return_value.__enter__.return_value=partial
            with self.assertRaisesRegex(ValueError,"missing done"):
                recovery.tracked_post(self.state,self.b,dict(model=self.b.model,stream=False),10)
        self.assertEqual(self.snapshot()["output"]["phase"],"error")
        self.assertEqual(self.state["model_usage"][0]["errors"],1)

    def test_broker_failure_does_not_change_model_or_browser(self):
        self.db.get=Mock(side_effect=ConnectionError("offline"))
        self.db.set=Mock(side_effect=ConnectionError("offline"))
        answer=httpx.Response(200,request=self.request,json=dict(message=dict(content="ok")))
        with patch("farm_live.connect",return_value=None),patch.object(httpx,"post",return_value=answer):
            self.assertIs(recovery.tracked_post(self.state,self.b,dict(model=self.b.model),10),answer)
        live.capture(self.job,dict(image="/9j/test"),self.state)
        self.assertIsNone(self.snapshot()["output"])

    def test_browser_hook_and_latest_frame(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root,"heartbeat.json").touch()
            report=dict(image="/9j/initial",qa_results=[dict(frames=[dict(image="/9j/frame")]),
                       dict(failure_image="/9j/failure",status="FAIL")])
            def send(path,payload):
                path.with_name("output.json").write_text(json.dumps(dict(text=report)))
            with patch.dict("os.environ",RENDER_DIR=root),patch.object(d,"send",side_effect=send):
                self.assertEqual(d.check({},entry="index.html"),report)
            snap=self.snapshot()["preview"]
            self.assertEqual(snap["image"],"/9j/failure")
            self.assertEqual(snap["label"],"Browser check failed")
            self.assertNotIn("preview",live.snapshot(self.job,snap["id"]))
            self.assertEqual(self.db.ttl[live.key(self.job,"preview")],live.PREVIEW_TTL)
            live.capture(self.job,dict(image="/9j/new"),self.state)
            self.assertEqual(self.snapshot()["preview"]["image"],"/9j/new")
            live.capture(self.job,dict(image="not an image"),self.state)
            self.assertEqual(self.snapshot()["preview"]["image"],"/9j/new")

    def test_routes_bound_to_current_attempt(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        import jobs as j
        app=FastAPI()
        live.mount(app)
        with patch.object(j,"engine") as engine:
            db=engine.connect.return_value.__enter__.return_value
            db.execute.return_value.first.return_value=Mock(status="running",attempts=2)
            client=TestClient(app)
            self.assertFalse(client.post("/projects/job/live",json=dict(enabled=True,attempt=1)).json()["enabled"])
            r=client.post("/projects/job/live",json=dict(enabled=True,attempt=2))
            self.assertTrue(r.json()["enabled"])
            self.assertEqual(r.headers["cache-control"],"no-store")
            self.assertTrue(client.get("/projects/job/live").json()["enabled"])
            self.assertFalse(client.post("/projects/job/live",json=dict(enabled=False,attempt=2)).json()["enabled"])
            db.execute.return_value.first.return_value=None
            self.assertEqual(client.get("/projects/job/live").status_code,404)
