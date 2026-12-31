import json,unittest,time
from unittest.mock import patch
from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
import recovery as rec
import automatic_qa as qa

def advice(owner="Developer"):
    return tm.output(dict(owner=owner,cause="Incorrect amount",previous_failure="Missed rounding",strategy="Round once",verify="Check total"))

class Recovery(tm.TestCase):
    start=w.Builds.start
    history=w.Builds.history
    job=w.Builds.job

    def setUp(self):
        w.Builds.setUp(self)
        self.brief.update(autonomy=True,repairs=2)

    def test_escalate(self):
        self.brief.update(reviewer="review",diagnostician="boss")
        calls=[]
        replies=iter([w.EMPTY,w.edit(("x.py","","x=1")),tm.review("incorrect"),advice(),
                      w.EMPTY,w.edit(("x.py","","x=2")),tm.review("still incorrect"),advice(),
                      w.EMPTY,w.edit(("x.py","","x=3")),tm.review(),tm.output(dict(decision="pass",reason="looks fine"))])
        def answer(b,instruction,data,plan):
            if plan=="recovery":
                self.assertIn("Traceback",data["error"])
                self.assertIn("x.py",data["diff"])
                calls.append(b.model)
            return next(replies)
        r=self.job(answer)["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(calls,["dev","boss"])
        self.assertIn("Round once",(self.root/"LESSONS.md").read_text())
        self.assertEqual(len(r["commits"]),1)

    def test_replay(self):
        self.brief.update(reviewer="review")
        r=self.job([w.EMPTY,w.edit(("x.py","","x=1")),tm.review("wrong"),advice("Reviewer"),tm.review()])["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(len(r["reviews"]),2)

    def test_limits(self):
        token=tm.developer.call_state.set(None)
        self.addCleanup(tm.developer.call_state.reset,token)
        b=tm.developer.Brief(**self.brief,model_timeout=1100,output_tokens=8192,context_tokens=32768,adaptive=False)
        with patch.object(tm.developer,"resolve_think",return_value=(None,None)),patch.object(rec.httpx,"post") as post:
            post.return_value=rec.httpx.Response(200,request=rec.httpx.Request("POST","http://ollama:11434/api/chat"),json={"message":{"content":advice()}})
            tm.developer._generate(b,"test",{},"recovery")
            kw=post.call_args.kwargs
            self.assertEqual(kw["timeout"],1100)
            self.assertEqual(kw["json"]["options"]["num_predict"],8192)
            self.assertEqual(kw["json"]["options"]["num_ctx"],32768)

    def test_qa(self):
        b=tm.developer.Brief(**self.brief)
        bad=dict(name="Wave",steps=[dict(action="wait",value="500")])
        good=dict(name="HUD",steps=[dict(action="visible",selector="#hud")])
        fix=dict(name="Wave",steps=[dict(action="text",selector="#hud",value="Wave")])
        with patch.object(tm.developer,"generate",side_effect=[tm.output(dict(cases=[good,bad])),tm.output(dict(cases=[fix]))]):
            self.assertEqual(qa.create(b,{"log":[]},lambda *args:None),[good,fix])

    def test_secrets(self):
        self.assertNotIn("sensitive",rec.clean('password="sensitive" Authorization: Bearer sensitive'))

    def test_role_repair(self):
        b=tm.developer.Brief(**self.brief)
        token=tm.developer.call_state.set({"log":[]})
        try:
            responses=iter([tm.plan(tm.ticket("Wrong")),tm.plan(tm.ticket("One"),tm.ticket("Two"))])
            def gen(b,instruction,data,plan):
                if "correction_context" in data:self.assertIn("received 1",data["correction_context"]["error"])
                return next(responses)
            out=rec.role_call(b,"plan",{"ordered_tasks":["One","Two"]},"assign",gen)
            self.assertEqual(len(json.loads(out)["tickets"]),2)
        finally:tm.developer.call_state.reset(token)

    def test_timeout_retry(self):
        b=tm.developer.Brief(**self.brief)
        token=tm.developer.call_state.set({"log":[],"started":time.time()})
        try:
            with patch.object(rec.httpx,"post",side_effect=[rec.httpx.ReadTimeout("late"),rec.httpx.Response(200)]) as post,patch.object(rec.time,"sleep"):
                self.assertEqual(rec.request(b,{},600).status_code,200)
                self.assertEqual(post.call_count,2)
        finally:tm.developer.call_state.reset(token)
