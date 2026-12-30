import os,unittest
from tests.legacy import test_181 as old
from tests.legacy import test_automatic_qa as q
from tests.legacy.test_181 import tm,g,case,goal,fill,web,wb,ENTRY
restart=dict(action="click",selector="#restart")
play=dict(action="click",selector="#play")
def timeout():
    return dict(issues=[],qa_results=[dict(status="UNVERIFIED",trace=[dict(step=1,action="click")],detail="Locator.click: Timeout 1200ms exceeded.")])
def answer(c):
    return tm.output(dict(cases=[c]))

class Interaction(tm.TestCase):
    setUp=web.Web.setUp
    job=web.Web.job
    start=web.Web.start
    history=web.Web.history

    def build(self,reports,answers):
        web.Web.files(self)
        self.client.post(self.url+"/git",json={"action":"commit","message":"base","version":self.history()["version"]}).raise_for_status()
        self.brief.update(automatic_qa=True,lock_html=False,smart_route=True,verbose=True,repairs=3)
        with tm.patch.object(tm.developer,"check",side_effect=[q.PASS,q.PASS]+reports+[q.PASS]) as check:
            r=self.job([answer(case(fill)),q.SCOPE,tm.output(dict(reads=[dict(path=ENTRY)])),wb.edit((ENTRY,"<p>B</p>","<p>C</p>"))]+answers)
        # Probe, baseline, candidate runs, then baseline again if the case changed.
        candidate=check.call_args_list[2].args[0]
        self.assertNotEqual(candidate,check.call_args_list[0].args[0])
        self.assertEqual(sum(call.args[0]==candidate for call in check.call_args_list),len(reports))
        return r

    def test_followup(self):
        r=self.build([old.failure(fill),timeout(),dict(issues=[],qa_results=[dict(status="PASS")])],[answer(case(restart)),answer(case(play))])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(len(r["result"]["dev_attempts"]),1)
        self.assertEqual(len(r["result"]["qa_revisions"]),2)

    def test_pause(self):
        r=self.build([old.failure(fill),timeout()],[answer(case(restart)),answer(case(restart))])
        self.assertEqual(r["status"],"paused")
        self.assertFalse(r["result"].get("dev_attempts"))
        self.assertEqual((self.root/ENTRY).read_text(),web.HTML)

    def test_protect(self):
        row=timeout()["qa_results"][0]
        self.assertTrue(g.invalid(row))
        self.assertFalse(g.invalid(dict(row,status="FAIL")))
        self.assertFalse(g.safe(case(restart),case(play),row))
        self.assertTrue(g.safe(case(restart),dict(name="Victory check",steps=[play,restart,goal]),row))
        self.assertFalse(g.safe(case(restart),dict(name="Victory check",steps=[play,restart,dict(goal,value="Ready")]),row))
        for report in [timeout(),dict(issues=["broken"],qa_results=[row]),dict(issues=[],qa_results=[row,dict(status="FAIL")])]:
            self.assertIs(g.repair(None,dict(qa_previous=1 if report==timeout() else 0),[case(restart)],report,None,None,None),report)

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_browser(self):
        import renderer
        from playwright.sync_api import sync_playwright
        files={"app.js":"","style.css":"","index.html":"""<p id="status">Ready</p><button hidden id="restart">Restart</button><button id="play" onclick="document.querySelector('#status').textContent='Victory'">Play</button>"""}
        with sync_playwright() as pw:
            rows=renderer.test_project(pw,files,cases=[case(restart),case(play)])["qa_results"]
        self.assertTrue(g.timed_out(rows[0]),rows[0]["detail"])
        self.assertEqual(rows[1]["status"],"PASS")
