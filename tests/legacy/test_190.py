from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
from tests.legacy import test_automatic_qa as q
import specialists
from copy import deepcopy

design=dict(approach="Keep behaviour",dependencies=["Shop"],risks=[],checks=["Spend gold"])
class Roles(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    def test_pipeline(self):
        self.brief.update(automatic_qa=True,lock_html=False,manager="boss",architect="review",qa_model="backup",diagnostician="review")
        replies=iter([tm.output(design),tm.plan(tm.ticket("Shop")),q.PLAN,q.SCOPE,w.EMPTY,w.edit(("index.html","",q.HTML)),tm.decision("accept"),tm.output(dict(decision="pass",reason="Final verdict"))])
        calls={}
        def gen(b,msg,data,plan):
            calls[plan]=(b.model,data)
            return next(replies)
        with tm.patch.object(tm.developer,"check",return_value=deepcopy(q.PASS)):
            r=self.job(gen)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(calls["architecture"][0],"review")
        self.assertEqual(calls["qa_plan"][0],"backup")
        self.assertEqual(calls["qa_scope"][0],"backup")
        self.assertEqual(calls["qa_final"][0],"review")
        self.assertEqual(calls["assign"][1]["workspace_context"]["advisory_architecture"],design)
        self.assertEqual(calls["ws_edit"][1]["advisory_architecture"],design)
        self.assertEqual(len(r["result"]["commits"]),1)

    def test_bad_architect(self):
        self.brief.update(architect="boss")
        r=self.job(["{}",w.EMPTY,w.edit(("ok.py","","a=1"))])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertNotIn("architecture",r["result"])

    def test_recheck(self):
        self.brief.update(automatic_qa=True,qa_model="backup",smart_route=True,lock_html=False)
        fail=dict(issues=[],qa_results=[dict(status="FAIL",detail="wrong gold")])
        with tm.patch.object(tm.developer,"check",side_effect=[fail,deepcopy(q.PASS)]):
            r=self.job([q.PLAN,q.SCOPE,w.EMPTY,w.edit(("index.html","",q.HTML))])
        self.assertEqual(r["status"],"paused")
        self.assertFalse(r["result"]["qa_rechecks"][0]["confirmed"])
        self.assertFalse(r["result"].get("dev_attempts"))
        self.assertFalse((self.root/"index.html").exists())

    def test_repeat(self):
        b=tm.developer.Brief(**self.brief,qa_model="backup")
        state=dict(log=[])
        fail=dict(issues=[],qa_results=[dict(status="FAIL",detail="wrong gold")])
        with tm.patch.object(tm.developer,"check",return_value=deepcopy(fail)):
            specialists.confirm(b,state,[q.CASE],fail,{},"index.html",lambda *a:None)
        self.assertTrue(state["qa_rechecks"][0]["confirmed"])
        self.assertEqual(fail["qa_results"][0]["status"],"FAIL")

    def test_unknown(self):
        self.brief["architect"]="unknown"
        self.assertEqual(self.client.post("/projects",json=self.brief).status_code,422)
