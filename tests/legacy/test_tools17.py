import os,unittest
from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
import agent_tools as tools
from tests.legacy import test_automatic_qa as q

class Tools(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    def test_agent(self):
        self.job([w.EMPTY,w.edit(("lib.py","","def price(): return 10"),("main.py","","from lib import price"))])
        self.brief.update(tool_rounds=4,self_review=True,reviewer="review",prompt="Raise the price")
        calls=[]
        replies=iter([w.EMPTY,tm.output(dict(action="definition",query="price")),
                      tm.output(dict(action="references",query="price")),
                      tm.output(dict(action="read",path="lib.py",query="price")),
                      tm.output(dict(action="ready")),w.edit(("lib.py","return 10","return 15")),tm.review(),tm.review()])
        def answer(b,instruction,data,plan):
            if plan=="review":calls.append(b.model)
            if plan=="ws_edit":
                self.assertEqual(data["snippets"][0]["path"],"lib.py")
                self.assertIn("main.py",data["project_memory"])
            return next(replies)
        result=self.job(answer)
        self.assertEqual(result["status"],"done",result["result"]["log"])
        self.assertEqual(calls,["dev","review"])
        self.assertEqual(len(result["result"]["tool_history"]),3)
        self.assertIn("return 15",(self.root/"lib.py").read_text())
        self.assertIn("PROJECT.md",result["result"]["commits"][0]["paths"])
    def test_search(self):
        (self.root/"main.py").write_text("def hello(): pass")
        (self.root/".env").write_text("hello")
        self.assertEqual(len(tools.lookup(self.root,["main.py",".env"],"definition","hello")["matches"]),1)
        self.assertFalse(tools.lookup(self.root,["main.py"],"search",".*")["matches"])
    def test_reject(self):
        self.brief.update(self_review=True)
        result=self.job([w.EMPTY,w.edit(("a.py","","a=2")),tm.review("Wrong value")])
        self.assertEqual(result["status"],"paused")
        self.assertFalse((self.root/"a.py").exists())
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_saved(self):
        import renderer,automatic_qa as qa
        from playwright.sync_api import sync_playwright
        (self.root/"index.html").write_text(q.HTML)
        qa.save(self.root,dict(qa_cases=[q.CASE],qa_results=[dict(q.PASS["qa_results"][0],name=q.CASE["name"])]))
        with sync_playwright() as pw:
            with tm.patch.object(tm.developer,"check",side_effect=lambda *a,**kw:renderer.test_project(pw,*a,**kw)):
                self.assertEqual(tools.tests(self.root)["cases"][0]["status"],"PASS")
