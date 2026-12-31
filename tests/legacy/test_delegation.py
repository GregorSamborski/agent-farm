from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
from unittest.mock import patch
import delegation

def reply(action,target=""):
    return tm.output(dict(action=action,target=target,reason="Not my role",findings="Check path data"))

class Handoff(tm.TestCase):
    start=w.Builds.start
    history=w.Builds.history
    job=w.Builds.job
    def setUp(self):
        w.Builds.setUp(self)
        self.brief.update(autonomy=True,delegation=True,repairs=2,alternate="backup",manager="boss")

    def test_refusal(self):
        decline=tm.output(dict(reads=[],decline=dict(target="Alternate",reason="Need help",findings="Check path data")))
        calls=[]
        replies=iter([tm.plan(tm.ticket("[IMPLEMENT] Create x.py")),decline,reply("accept"),w.EMPTY,w.edit(("x.py","","x=1")),tm.decision("accept")])
        def answer(b,instruction,data,plan):
            if plan=="ws_edit":calls.append((b.model,data["handoff"][0]["findings"]))
            return next(replies)
        r=self.job(answer)["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(calls,[("backup","Check path data")])
        self.assertEqual(r["tickets"][0]["tries"],1)

    def test_loop(self):
        b=tm.developer.Brief(**self.brief,reviewer="review")
        with patch.object(tm.developer,"generate",side_effect=[reply("forward","Developer"),reply("forward","Reviewer"),tm.output(dict(target="Alternate",reason="Use backup"))]) as gen:
            actor,replay=delegation.route(b,{"log":[]},{"task":"test","check":"test","tries":1},1,lambda *a:None,"dev","dev","Reviewer",True)
            self.assertEqual((actor,replay,gen.call_count),("backup",False,3))

    def test_unknown(self):
        b=tm.developer.Brief(**self.brief)
        with patch.object(tm.developer,"generate",return_value=tm.output(dict(target="unknown",reason="mistake"))):
            actor,replay=delegation.route(b,{"log":[]},{"task":"test","check":"test","tries":1},1,lambda *a:None,"dev","dev","unknown")
            self.assertEqual((actor,replay),("backup",False))

    def test_foreman_delegates_browser_repair_to_backup(self):
        import base64
        import foreman_control as fc
        self.brief.update(qa_model="review",automatic_qa=True,lock_html=False)
        from tests.legacy import test_automatic_qa as q
        bad=q.HTML.replace("Gold 50","Gold 40")
        writers=[]
        observations=[]
        def answer(b,instruction,data,plan):
            if plan=="assign":
                return tm.plan(tm.ticket("Shop"))
            if plan=="qa_plan":
                return q.PLAN
            if plan=="qa_scope":
                return q.SCOPE
            if plan=="ws_read":
                return w.read("index.html") if observations else w.EMPTY
            if plan=="ws_edit":
                writers.append(b.model)
                return w.edit(("index.html","",bad))
            if plan=="coverage":
                return q.DEFECT if "failures" in data else tm.output(dict(checks=[dict(proven=True,reason="Purchase assertion proves the requested amount")]))
            if plan=="assess":
                return tm.decision("accept")
            if plan=="arbitrate":
                self.assertEqual(b.model,"boss")
                key="edit_"+fc.fingerprint("backup")[:12]
                self.assertIn(key,data["choices"])
                return tm.output(dict(target=key,reason="Correct the amount to 50"))
            if plan=="ws_lines":
                writers.append(b.model)
                self.assertIn("Gold 40",str(data["snippets"]))
                return w.replace("index.html",q.HTML)
            self.fail("Unexpected model stage: "+str(plan))
        def browser(files,*args,**kwargs):
            self.assertFalse((self.root/"index.html").exists())
            cases=kwargs.get("cases")
            if not cases:
                return dict(issues=[])
            self.assertEqual(cases,[q.CASE])
            html=base64.b64decode(files["index.html"]["data"]).decode()
            observations.append(html)
            return q.PASS if html==q.HTML else dict(issues=[],qa_results=[dict(status="FAIL",detail="Gold 40")])
        with patch.object(tm.developer,"check",side_effect=browser):
            r=self.job(answer)["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(writers,["dev","backup"])
        self.assertIn(bad,observations)
        self.assertEqual(observations[-1],q.HTML)
        self.assertEqual(r["qa_results"][0]["status"],"PASS")
        self.assertEqual(len(r["commits"]),1)
        self.assertEqual((self.root/"index.html").read_text(),q.HTML)
