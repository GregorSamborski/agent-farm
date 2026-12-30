from tests.legacy import test_workspace_web as web
from tests.legacy import test_automatic_qa as q
from tests.legacy.test_workspace_web import tm,w
from workspace_tasks import classify

class Tests(tm.TestCase):
    setUp=web.Web.setUp
    job=web.Web.job
    start=web.Web.start
    history=web.Web.history
    def verify(self,report):
        web.Web.files(self)
        self.client.post(self.url+"/git",json={"action":"commit","message":"base","version":self.history()["version"]}).raise_for_status()
        version=self.history()["version"]
        self.brief.update(prompt="Verify that enemies follow the visible yellow path, multiple enemies exist simultaneously, towers attack them, and wave numbers increase only after completing a wave.",automatic_qa=True,manager="boss",diagnostician="review")
        calls=[]
        def answer(b,instruction,data,plan):
            calls.append(plan)
            if plan=="qa_scope":return q.SCOPE
            return q.PLAN if plan=="qa_plan" else tm.output(dict(decision="pass",reason="Test verdict"))
        with tm.patch.object(tm.developer,"check",return_value=report) as check:
            r=self.job(answer)
            self.assertEqual(check.call_count,2)
            self.assertEqual(check.call_args_list[0].kwargs["cases"][0]["name"],"Inspect starting page")
            self.assertEqual(check.call_args.kwargs["cases"],[q.CASE])
        self.assertEqual(calls,["qa_plan","qa_scope","qa_final"])
        self.assertEqual(version,self.history()["version"])
        self.assertFalse(r["result"]["commits"])
        return r
    def test_pass(self):
        self.assertEqual(self.verify(q.PASS)["status"],"done")
    def test_missing(self):
        self.assertEqual(self.verify(tm.OK)["status"],"paused")
    def test_types(self):
        self.assertEqual([classify(x) for x in ["Fix waves","Draw map","Verify game","[REVIEW] file","Zdiagnozuj błąd"]],["FIX","IMPLEMENT","TEST","REVIEW","DIAGNOSE"])
    def test_schema(self):
        for flag in [False,True]:
            modes=w.line_schema([dict(path="a",whole=True),dict(path="b",whole=flag)])["$defs"]["RangeEdit"]["properties"]["mode"]["enum"]
            self.assertEqual("whole" in modes,flag)
