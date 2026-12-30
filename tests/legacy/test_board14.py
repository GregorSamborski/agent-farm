import os,unittest
from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
import recovery,developer_ui

class Board(tm.TestCase):
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    setUp=w.Builds.setUp
    def test_order(self):
        self.brief.update(manager="boss",cards=[dict(kind="IMPLEMENT",task=x,check="Exists") for x in ["Make A","Make B"]])
        r=self.job([w.EMPTY,w.edit(("a.py","","a=1")),tm.decision("accept"),w.EMPTY,w.edit(("b.py","","b=2")),tm.decision("accept")])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual([x["paths"] for x in r["result"]["tickets"]],[["a.py"],["b.py"]])
    def test_readonly(self):
        self.brief.update(cards=[dict(kind="TEST",task="Make A",check="Exists")])
        r=self.job([])
        self.assertIn("web entry",r["result"]["pause_reason"])
        self.assertFalse(r["result"]["commits"])
    def test_usage(self):
        state={}
        with tm.patch.object(recovery.httpx,"post") as m:
            m.return_value.json.return_value=dict(eval_count=4,prompt_eval_count=50,eval_duration=1000000000,done_reason="length")
            recovery.tracked_post(state,tm.developer.Brief(**self.brief),{},2)
        self.assertEqual(state["model_usage"][0]["limits"],1)
        self.assertEqual(state["model_usage"][0]["output"],4)
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_board(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM_BIN"],args=["--no-sandbox"])
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.route("**/*",lambda route:route.fulfill(body=developer_ui.PAGE,content_type="text/html") if route.request.resource_type=="document" else route.fulfill(json={"models":[]} if "chat/models" in route.request.url else []))
            page.goto("http://farm.invalid/")
            page.evaluate("()=>{$('workspace').add(Object.assign(new Option('ws','ws'),{selected:true}));$('workspace').selectedOptions[0].dataset.name='demo';wsView();$('draftBoard').open=true}")
            page.click("#newCard",timeout=2000)
            page.fill("#draftCards input:first-of-type >> nth=0","Build menu")
            page.click("#saveBoard")
            page.click("#newCard")
            page.on("dialog",lambda d:d.accept())
            page.click("#loadBoard")
            self.assertEqual(page.locator("#draftCards .card14").count(),1)
            page.evaluate("()=>runBoard($('out'),{workspace:'ws',tickets:[{task:'Demo',status:'done'}]},{status:'done'})")
            self.assertEqual(page.locator(".lane14").count(),3)
            self.assertFalse(errors)
            browser.close()
