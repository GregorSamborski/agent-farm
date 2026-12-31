import os,unittest
from tests.legacy import test_workspace_web as web
from tests.legacy import test_automatic_qa as q
from tests.legacy.test_workspace_web import tm,wb,ENTRY
import qa_guard as g

click=dict(action="click",selector=".tower-button")
fill=dict(action="fill",selector="#status",value="force_victory")
goal=dict(action="text",selector="#status",value="Victory")
def case(action):
    return dict(name="Victory check",steps=[action,goal])
def failure(action):
    return dict(issues=[],qa_results=[dict(status="UNVERIFIED",trace=[dict(step=1,action=action["action"])],detail="Locator.fill: Error: Element is not an <input>" if action==fill else "strict mode violation")])

class Guard(tm.TestCase):
    setUp=web.Web.setUp
    job=web.Web.job
    start=web.Web.start
    history=web.Web.history
    def test_safe(self):
        for old,new in [(click,dict(click,label="Basic")),(fill,dict(action="click",selector="#play"))]:
            row=failure(old)["qa_results"][0]
            self.assertTrue(g.safe(case(old),case(new),row))
            self.assertFalse(g.safe(case(old),dict(case(new),steps=[new,dict(goal,value="Other")]),row))
            self.assertFalse(g.invalid(dict(row,status="FAIL")))
    def test_empty(self):
        self.brief.update(alternate="backup",repairs=3,smart_route=True)
        replies=iter([ValueError("Empty model response from dev during ws_read"),ValueError("Empty model response from backup during ws_read"),ValueError("Empty model response from dev during ws_read"),wb.EMPTY,wb.edit(("a.py","","a=2"))])
        actors=[]
        def generate(b,*args):
            actors.append(b.model)
            ans=next(replies)
            if isinstance(ans,Exception):raise ans
            return ans
        r=self.job(generate)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(actors,["dev","backup","dev","backup","backup"])
        self.assertEqual(len(r["result"]["dev_attempts"]),1)
    def candidate(self,answer):
        web.Web.files(self)
        self.client.post(self.url+"/git",json={"action":"commit","message":"base","version":self.history()["version"]}).raise_for_status()
        self.brief.update(automatic_qa=True,lock_html=False,smart_route=True,verbose=True)
        return self.job([tm.output(dict(cases=[case(click)])),q.SCOPE,tm.output(dict(reads=[dict(path=ENTRY)])),wb.edit((ENTRY,"<p>B</p>","<p>C</p>")),tm.output(dict(cases=[answer]))])
    def test_pause(self):
        with tm.patch.object(tm.developer,"check",return_value=failure(click)):
            r=self.candidate(case(click))
        self.assertEqual(r["status"],"paused")
        self.assertIn("<p>C",r["result"]["pending_qa_diff"])
        self.assertFalse(r["result"].get("dev_attempts"))
        self.assertEqual((self.root/ENTRY).read_text(),web.HTML)
    def test_recheck(self):
        with tm.patch.object(tm.developer,"check",side_effect=[q.PASS,q.PASS,failure(click),q.PASS,q.PASS]) as check:
            r=self.candidate(case(dict(click,label="Basic")))
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(check.call_count,5)
        self.assertEqual(check.call_args_list[2].args[0],check.call_args_list[3].args[0])
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_live(self):
        import renderer
        from playwright.sync_api import sync_playwright
        files={"app.js":"","style.css":"","index.html":"""<p id="status">Ready</p><button class="tower-button">Other</button><button class="tower-button" onclick="document.querySelector('#status').textContent='Victory'">Basic (45)</button>"""}
        with sync_playwright() as pw:
            r=renderer.test_project(pw,files,cases=[case(click),case(fill),case(dict(click,label="Basic (45)"))])
        rows=r["qa_results"]
        self.assertTrue(all(g.invalid(x) for x in rows[:2]),str(rows[1]["detail"]))
        self.assertEqual(rows[2]["status"],"PASS",rows[2]["detail"])
