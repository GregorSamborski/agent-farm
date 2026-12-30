import os, unittest
from tests.legacy import test_workspace_build as wb
from tests.legacy import test_manager as tm
import workspace_build as w

HTML="""<!doctype html>
<html><head><title>Test</title><link rel="stylesheet" href="./styles.css"></head>
<body><main></main>
<p>A</p>
<p>B</p>
<script type="module" src="./main.js"></script></body></html>"""
ENTRY="src/index.html"

class Web(tm.TestCase):
    setUp=wb.Builds.setUp
    job=wb.Builds.job
    start=wb.Builds.start
    history=wb.Builds.history

    def files(self):
        for name,value in {ENTRY:HTML,"src/styles.css":"body{color:red}",
            "src/main.js":'import {x} from "./lib/x.js"; document.querySelector("main").textContent=x;',
            "src/lib/x.js":'export const x="MODULE OK";'}.items():
            path=self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(value)

    def test_retry(self):
        self.files()
        self.client.post(self.url+"/git",json={"action":"commit","message":"base","version":self.history()["version"]}).raise_for_status()
        self.brief.update(repairs=1,reviewer="review",lock_html=False)
        read=tm.output(dict(reads=[dict(path=ENTRY)]))
        fix=tm.output(dict(edits=[dict(path=ENTRY,mode="lines",first=5,last=5,replace="<p>C</p>")]))
        with tm.patch.object(tm.developer,"check",return_value=tm.OK):
            r=self.job([read,wb.edit((ENTRY,"<p>","replace")),read,fix,tm.review()])
        self.assertEqual(r["status"],"done",str(r["result"].get("log"))[:900])
        self.assertEqual((self.root/ENTRY).read_text(),HTML.replace(">B<",">C<"))
        view=w.source_view(self.root,["src/main.js"])
        self.assertIn("<title>Test</title>",view["files"][ENTRY])
        self.assertEqual(view["html"]["scripts"][0][1],"module")

    def test_whole(self):
        self.files()
        reads=w.numbered_reads(self.root,[dict(path=ENTRY,offset=0,text=HTML)])
        patch=w.RangePatch(edits=[dict(path=ENTRY,mode="whole",first=0,last=0,replace=HTML+"\n<!--end-->")])
        with self.assertRaises(ValueError):
            w.line_patch(self.root,[dict(reads[0],whole=False)],patch,False)
        w.line_patch(self.root,reads,patch,False)
        self.assertTrue((self.root/ENTRY).read_text().endswith("<!--end-->"))

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium and Playwright")
    def test_modules(self):
        import renderer
        from playwright.sync_api import sync_playwright
        self.files()
        files=w.web_bundle(self.root)
        with sync_playwright() as pw:
            result=renderer.test_project(pw,files,entry=ENTRY)
            self.assertFalse(result["issues"],result["issues"])
            self.assertEqual(set(result["resources"]),set(files))
            del files["src/lib/x.js"]
            result=renderer.test_project(pw,files,entry=ENTRY)
            self.assertIn("lib/x.js",str(result["issues"]))

    def test_html_acceptance(self):
        self.brief.update(manager="boss",reviewer="review",prompt="Add basic HTML structure",lock_html=False)
        task=dict(task=self.brief["prompt"],owner="primary",check="All required files exist",
                  directive=dict(priority="P0",problem="Missing HTML",required_changes=["Create "+ENTRY],
                                 acceptance_criteria=["All required files exist"]))
        with self.assertRaises(ValueError):
            w.creation_paths(task,self.root)
        with tm.patch.object(tm.developer,"check",return_value=dict(issues=[],image="preview")):
            r=self.job([tm.plan(task),wb.EMPTY,wb.edit((ENTRY,"","<html><head></head><body>OK</body></html>")),tm.review()])
        self.assertEqual(r["status"],"done",str(r["result"]["log"])[:500])
        self.assertEqual(len(r["result"]["commits"]),1)
        task["check"]="Game must start"
        self.assertFalse(w.creation_paths(task,self.root))

    def test_create_proof(self):
        self.brief.update(manager="boss",prompt="Define configuration")
        task=dict(task=self.brief["prompt"],owner="primary",check="All required files exist",
                  directive=dict(priority="P0",problem="Missing configuration",required_changes=["Create config.js"],
                                 acceptance_criteria=["All required files exist"]))
        r=self.job([tm.plan(task),wb.EMPTY,wb.edit(("config.js","","const speed=1;")),tm.decision("accept")])
        self.assertEqual(r["status"],"done",str(r["result"]["log"])[:500])
        self.assertEqual(r["result"]["tickets"][0]["proof"][0]["file"],"config.js")
