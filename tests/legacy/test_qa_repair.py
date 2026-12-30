import os,unittest
from tests.legacy import test_automatic_qa as q
from tests.legacy import test_workspace_web as web
from tests.legacy import test_automatic_qa as q
from tests.legacy.test_workspace_web import tm,w
from workspace_tasks import compatible
import automatic_qa as qa

def case(selector,value,delay):
    return dict(name="wave-hud-increments-after-wave-clears",steps=[dict(action="wait",value=str(delay)),dict(action="text",selector=selector,value=value)])

old=case("#wave","Wave 2",3500)
new=case("#status","Wave: 2",32000)
class Fix(tm.TestCase):
    setUp=web.Web.setUp
    job=web.Web.job
    start=web.Web.start
    history=web.Web.history
    def test_protect(self):
        self.assertFalse(compatible(old,case("#status","Wave: 1",100),[dict(id="status")]))
        self.assertFalse(compatible(old,new,[]))
        self.assertTrue(compatible(old,new,[dict(id="status")]))
        qa.Case.model_validate(new)
    def test_repair(self):
        web.Web.files(self)
        self.client.post(self.url+"/git",json={"action":"commit","message":"base","version":self.history()["version"]}).raise_for_status()
        version=self.history()["version"]
        self.brief.update(prompt="Verify second wave",automatic_qa=True,manager="boss",diagnostician="review",autonomy=True,repairs=2)
        fail=dict(issues=[],observed=[dict(id="status")],qa_results=[dict(status="FAIL",detail="not visible")])
        ok=dict(issues=[],qa_results=[dict(status="PASS",detail="Observed wave 2")])
        with tm.patch.object(tm.developer,"check",side_effect=[q.PASS,fail,fail,ok]) as check:
            r=self.job([tm.output(dict(cases=[old])),q.SCOPE,tm.output(dict(decision="unsure",reason="wrong ID")),tm.output(dict(cases=[new])),tm.output(dict(decision="pass",reason="wave observed"))])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(check.call_count,4)
        self.assertEqual(version,self.history()["version"])
        self.assertEqual(r["result"]["qa_cases"],[new])
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_live(self):
        import renderer
        from playwright.sync_api import sync_playwright
        files={"app.js":"","style.css":"","index.html":'<p id="status">Wave: 10</p><script>setTimeout(()=>document.querySelector("#status").textContent="Wave: 2",3800)</script>'}
        with sync_playwright() as pw:
            r=renderer.test_project(pw,files,cases=[case("#wave","Wave 1",0),case("#status","Wave: 1",0),case("#status","Wave: 2",4200)])
        self.assertEqual(r["observed"][0]["id"],"status")
        self.assertEqual([x["status"] for x in r["qa_results"]],["FAIL","FAIL","PASS"])
