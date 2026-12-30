import os,tempfile,unittest
from pathlib import Path
from tests.legacy import test_manager as tm
import automatic_qa as qa,workspace_build as w
from unittest.mock import patch,Mock
d=tm.developer

def example(i,n):
    return dict(name=f"Case {i}",steps=[dict(action="wait",value=str(n)),dict(action="visible",selector="#x"+str(i))])

class Fix(unittest.TestCase):
    def setUp(self):
        self.b=d.Brief(workspace="sample",name="demo",model="dev",prompt="Fix test")
    def test_log(self):
        cases=[example(i,n) for i,n in enumerate([5000,0,30000,1000,500,0,30000])]
        tests=qa.merge_cases(cases,cases)
        self.assertEqual([qa.wait_budget(batch) for batch in qa.batches(tests)],[36500,30000])
        with patch.object(d,"check",side_effect=[dict(issues=[],qa_results=[dict(status="PASS")]*5),dict(issues=[],qa_results=[dict(status="FAIL",detail="last")])]):
            report=qa.run_browser({},False,"index.html",tests)
        state=dict(qa_cases=tests)
        qa.results(state,report)
        self.assertEqual(state["qa_results"][5]["status"],"UNVERIFIED")
        self.assertEqual(state["qa_results"][6]["detail"],"last")
    def test_boundaries(self):
        self.assertEqual([len(x) for x in qa.batches([example(i,5000) for i in range(13)])],[12,1])
        self.assertEqual(len(qa.merge_cases([example(1,10)],[example(1,20)])),2)
    def test_empty(self):
        for success in [True,False]:
            replies=[Mock(),Mock()]
            for i,r in enumerate(replies):
                r.status_code=200
                r.json.return_value=dict(message=dict(content="{}" if success and i else " "))
            with patch.object(d,"resolve_think",return_value=(None,None)),patch("recovery.request",side_effect=replies) as post:
                if success:self.assertEqual(d._generate(self.b,"Read",{},"ws_read"),"{}")
                else:
                    with self.assertRaisesRegex(ValueError,"Empty model response"):d._generate(self.b,"Read",{},"ws_read")
                self.assertEqual(post.call_count,2)
    def test_range(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/"a.py").write_text("a=1\nb=2\n")
            reads=[dict(path="a.py",first=1,last=2,whole=True)]
            def reply(mode,path="a.py"):
                return tm.output(dict(edits=[dict(path=path,mode=mode,first=1,last=1,replace="a=3")]))
            with patch.object(d,"generate",side_effect=[reply("new"),reply("lines")]):
                change=w.range_request(root,self.b,"",dict(snippets=reads),lambda *a:None)
                w.line_patch(root,reads,change,True)
                self.assertEqual((root/"a.py").read_text(),"a=3\nb=2\n")
            with patch.object(d,"generate",return_value=reply("new")):
                with self.assertRaisesRegex(ValueError,"exists"):w.range_request(root,self.b,"",dict(snippets=reads),lambda *a:None)
            with patch.object(d,"generate",return_value=reply("new","b.py")):
                e=w.range_request(root,self.b,"",dict(snippets=reads),lambda *a:None).edits[0]
                self.assertEqual((e.first,e.last),(0,0))
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_real_batches(self):
        import renderer
        from playwright.sync_api import sync_playwright
        files={"index.html":"<p id='x'>OK</p>","style.css":"","app.js":""}
        cases=[dict(name=f"Check {i}",steps=[dict(action="text",selector="#x",value="OK",timeout_ms=10000+i)]) for i in range(7)]
        with sync_playwright() as pw,patch.object(d,"check",side_effect=lambda *a,**kw:renderer.test_project(pw,*a,**kw)) as check:
            result=qa.run_browser(files,False,None,cases)
            self.assertEqual(check.call_count,2)
            self.assertEqual([r["status"] for r in result["qa_results"]],["PASS"]*7)
