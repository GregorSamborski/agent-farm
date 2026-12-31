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

    def test_foreman_escalates_on_retained_candidate(self):
        import foreman_control as fc
        self.brief.update(manager="boss", alternate="backup", reviewer="review", delegation=True)
        repair_models=[]
        decisions=[]
        reviewed=[]
        def answer(b,instruction,data,plan):
            if plan=="assign":
                return tm.plan(tm.ticket("Build counter"))
            if plan=="ws_read":
                self.assertFalse((self.root/"x.py").exists())
                return w.read("x.py") if reviewed else w.EMPTY
            if plan=="ws_edit":
                return w.edit(("x.py","","x=1"))
            if plan=="review":
                content=data["candidate"]["files"]["x.py"]
                reviewed.append(content)
                return tm.review("amount incorrect") if content!="x=3" else tm.review()
            if plan=="assess":
                return tm.decision("accept")
            if plan=="arbitrate":
                self.assertEqual(b.model,"boss")
                target="edit_"+fc.fingerprint("dev" if not decisions else "backup")[:12]
                self.assertIn(target,data["choices"])
                decisions.append(target)
                return tm.output(dict(target=target,reason="Correct the amount incrementally"))
            if plan=="ws_lines":
                repair_models.append(b.model)
                self.assertIn("x="+str(len(repair_models)),str(data["snippets"]))
                return w.replace("x.py","x="+str(len(repair_models)+1))
            self.fail("Unexpected model stage: "+str(plan))
        r=self.job(answer)["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(repair_models,["dev","backup"])
        self.assertEqual(reviewed,["x=1","x=2","x=3"])
        self.assertEqual((self.root/"x.py").read_text(),"x=3")
        self.assertEqual(len(r["commits"]),1)

    def test_repair_requires_fresh_review(self):
        self.brief.update(reviewer="review")
        reviewed=[]
        def answer(b,instruction,data,plan):
            if plan=="ws_read":
                return w.read("x.py") if reviewed else w.EMPTY
            if plan=="ws_edit":
                return w.edit(("x.py","","x=1"))
            if plan=="review":
                content=data["candidate"]["files"]["x.py"]
                reviewed.append(content)
                self.assertFalse((self.root/"x.py").exists())
                return tm.review("wrong") if content=="x=1" else tm.review()
            if plan=="ws_lines":
                return w.replace("x.py","x=2")
            self.fail("Unexpected model stage: "+str(plan))
        r=self.job(answer)["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(reviewed,["x=1","x=2"])
        self.assertEqual(len(r["reviews"]),2)
        self.assertEqual(len(r["commits"]),1)
        self.assertEqual((self.root/"x.py").read_text(),"x=2")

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
