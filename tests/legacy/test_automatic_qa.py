import os,unittest,json
from tests.legacy import test_workspace_build as wb
from tests.legacy import test_manager as tm
import automatic_qa as auto

CASE=dict(name="Spend gold",steps=[dict(action="click",selector="#buy"),dict(action="text",selector="#gold",value="Gold 50")])
PLAN=tm.output(dict(cases=[CASE]))
# One executable case covering the only ticket in these workspace fixtures.
SCOPE=tm.output(dict(matches=[dict(case=1,ticket=1,evidence="direct",
                                   reason="The assertion checks the requested outcome.")]))
DEFECT=tm.output(dict(checks=[dict(proven=True,reason="Wrong amount after purchase")]))
HTML='<button id="buy" onclick="document.querySelector(\'#gold\').textContent=\'Gold 50\'">Buy</button><p id="gold">Gold 100</p>'
PASS=dict(issues=[],qa_results=[dict(status="PASS",detail="ok")])
class QA(tm.TestCase):
    setUp=wb.Builds.setUp
    job=wb.Builds.job
    start=wb.Builds.start
    history=wb.Builds.history

    def build(self,report,decision="pass"):
        self.brief.update(automatic_qa=True,lock_html=False,manager="boss",diagnostician="review")
        with tm.patch.object(tm.developer,"check",return_value=report) as check:
            r=self.job([tm.plan(tm.ticket("Shop")),PLAN,SCOPE,wb.EMPTY,wb.edit(("index.html","",HTML)),
                        *([DEFECT] if any(row["status"]=="FAIL" for row in report.get("qa_results",[])) else []),
                        tm.decision("accept"),tm.output(dict(decision=decision,reason="Final verdict"))])
            self.assertEqual(check.call_args.kwargs["cases"],[CASE])
        return r["result"]

    def test_save(self):
        r=self.build(PASS)
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(r["workspace_final"]["decision"],"pass")
        self.assertIn("[x] Spend gold",(self.root/auto.REPORT).read_text())
        self.assertEqual(auto.previous(self.root),[CASE])
        self.assertFalse(self.history()["dirty"])

    def test_missing(self):
        r=self.build(dict(issues=[]))
        self.assertFalse(r["commits"])
        self.assertEqual(r["qa_results"][0]["status"],"UNVERIFIED")

    def test_repair(self):
        r=self.build(PASS,"repair")
        self.assertFalse(r["commits"])
        self.assertIn("Final verdict",r["pause_reason"])

    def test_fail(self):
        r=self.build(dict(issues=[],qa_results=[dict(status="FAIL",detail="Wrong amount")]))
        self.assertFalse(r["commits"])
        self.assertIn("Wrong amount",r["pause_reason"])

    def test_standard(self):
        self.brief.update(automatic_qa=True,workspace="",manager="boss")
        with tm.patch.object(tm.developer,"check",return_value=PASS):
            r=self.job([tm.plan(tm.ticket("Shop")),PLAN,tm.FILES,tm.decision("accept")])["result"]
        self.assertTrue(r["passed"],r["log"])
        self.assertEqual(r["qa_results"][0]["status"],"PASS")

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Needs Chromium")
    def test_browser(self):
        import renderer
        from playwright.sync_api import sync_playwright
        files={"index.html":HTML,"style.css":"","app.js":""}
        cases=[CASE,dict(steps=CASE["steps"][1:]),dict(steps=[dict(action="manual")])]
        with sync_playwright() as pw:
            result=renderer.test_project(pw,files,cases=cases)
        self.assertEqual([x["status"] for x in result["qa_results"]],["PASS","FAIL","UNVERIFIED"],result["qa_results"])

    def test_existing(self):
        self.build(PASS)
        self.brief.update(prompt="Keep the shop")
        with tm.patch.object(tm.developer,"generate",return_value=PLAN):
            state={}
            suite=auto.create(tm.developer.Brief(**self.brief),state,lambda *a:None,self.root)
        self.assertEqual(suite,[CASE])
        self.assertEqual(state["qa_previous"],1)
        (self.root/auto.REPORT).write_text("Personal notes")
        with self.assertRaises(ValueError):
            auto.previous(self.root)
