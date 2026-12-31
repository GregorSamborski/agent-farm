import os,base64,json,unittest
from tests.legacy import test_manager as tm
import automatic_qa as qa
import visual_qa as v

class Recovery(tm.TestCase):
    def setUp(self):
        self.b=tm.developer.Brief(name="test",prompt="Verify restart",workspace="local",model="dev",autonomy=True,repairs=2,automatic_qa=True,visual_qa=True)
        self.state={"log":[]}
        self.entry="src/index.html"
        html=b'<p id="gold">Gold 0</p><button id="restart" onclick="document.querySelector(\'#gold\').textContent=\'Gold 150\'">Restart</button>'
        self.bundle={self.entry:dict(mime="text/html",data=base64.b64encode(html).decode())}

    def plan(self,delay,expected="Gold 150"):
        return json.dumps(dict(cases=[dict(name="restart resets gold",steps=[
            dict(action="click",selector="#restart"),dict(action="wait",value=delay),
            dict(action="text",selector="#gold",value=expected)])]))

    def recover(self,answer):
        progress=lambda *a:None
        with tm.patch.object(tm.developer,"generate",side_effect=[self.plan("briefly"),"{}",answer]):
            suite=qa.create(self.b,self.state,progress)
            qa.recover_skipped(self.b,self.state,suite,self.bundle,self.entry,progress)
        return suite

    def test_units(self):
        for v1 in [500,"500 ms","0.5 seconds","0,5s"]:
            self.assertEqual(qa.Item(action="wait",value=v1).value,"500")
        for bad in ["later","1.5",True,-1,"3 minutes","46s"]:
            with self.assertRaises(ValueError):qa.Plan.model_validate_json(self.plan(bad))

    def test_no_weaker_assertion(self):
        self.assertFalse(self.recover(self.plan("200","Gold")))
        self.assertTrue(qa.visual_target(self.state["qa_skipped"][0]))

    def test_missing_browser_evidence_is_not_visual(self):
        self.assertFalse(self.recover("{}"))
        with tm.patch.object(v,"choose",side_effect=ValueError("No vision")) as choose:
            v.inspect(self.b,self.state,{},self.bundle,self.entry,{},lambda *a:None)
            choose.assert_not_called()
        self.assertTrue(self.state["qa_skipped"])

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_restart(self):
        import renderer
        from playwright.sync_api import sync_playwright
        suite=self.recover(self.plan("100ms"))
        self.assertEqual(len(suite),1)
        self.assertFalse(self.state["qa_skipped"])
        with sync_playwright() as pw:
            report=renderer.test_project(pw,self.bundle,entry=self.entry,cases=suite)
        self.assertFalse(qa.results(self.state,report))
        self.assertEqual(self.state["qa_results"][0]["status"],"PASS")
