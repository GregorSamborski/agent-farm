from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
from tests.legacy.test_recovery import advice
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

    def test_qa_forward(self):
        self.brief.update(manager="",automatic_qa=True,lock_html=False)
        from tests.legacy import test_automatic_qa as q
        calls=[]
        replies=iter([q.PLAN,q.SCOPE,w.EMPTY,w.edit(("index.html","",q.HTML)),q.DEFECT,advice("QA"),reply("forward","Alternate"),reply("accept"),w.EMPTY,w.edit(("index.html","",q.HTML+" OK"))])
        def answer(b,instruction,data,plan):
            if plan=="ws_edit":calls.append(b.model)
            return next(replies)
        with patch.object(tm.developer,"check",side_effect=[dict(issues=[],qa_results=[dict(status="FAIL",detail="bad")]) for _ in range(2)]+[q.PASS]):
            r=self.job(answer)["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(calls,["dev","backup"])
