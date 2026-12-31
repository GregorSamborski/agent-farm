"""Regression for static section coverage and scroll evidence."""
import base64,os,unittest
from types import SimpleNamespace
from unittest.mock import Mock
import visual_qa as v
import renderer

IDS=["about","team","workflow","features","status"]
GOAL="Verify that all cards and section containers render with distinct borders and shadows in style.css."

def bundle(ids=IDS):
    html='<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0}section{height:570px;margin:10px;border:1px solid #dfe3ea;box-shadow:0 1px 3px #aaa}h2{font-size:36px}</style></head><body>'
    html+=''.join(f'<section id="{i}"><h2>{i}</h2><p>Content for {i}</p></section>' for i in ids)
    html+='</body></html>'
    return {'index.html':dict(mime='text/html',data=base64.b64encode(html.encode()).decode())}

class SectionScroll(unittest.TestCase):
    def plan(self,goal=GOAL,ids=IDS,**kwargs):
        return v.section_sweep(dict(targets=[dict(name=goal,target=0)],**kwargs),bundle(ids),'index.html')

    def test_exact_five_sections(self):
        plan=v.Sequence.model_validate_json(self.plan())
        self.assertEqual([x.selector for x in plan.steps],['#'+i for i in IDS])
        self.assertTrue(all(x.action=='scroll' for x in plan.steps))
        v.validate_experiments(plan,{0},[])
        self.assertEqual(v.selected_frames(plan.experiments()[0],False),[1,2,3,4,5,6])

    def test_no_repeat_or_partial_automatic_coverage(self):
        plan=v.Sequence.model_validate_json(self.plan())
        sig=[dict(e.model_dump(exclude_defaults=True),evidence_version=4) for e in plan.experiments()]
        self.assertIsNone(self.plan(avoid_sequences=[sig]))
        self.assertIsNone(self.plan(ids=['a','a']))
        self.assertIsNone(self.plan(ids=['a','b','c','d','e','f']))
        self.assertIsNone(self.plan('Click cards to open sections'))
        self.assertIsNone(self.plan('Verify mobile sections and card layout'))

    def test_scroll_validation(self):
        for args in [dict(selector=''),dict(selector='#x',value='3'),dict(selector='#x',x=1,y=1)]:
            with self.assertRaises(ValueError):
                v.Action(action='scroll',**args)
        self.assertEqual(v.Action(action="scroll",selector='a[href="#x"]').selector,'a[href="#x"]')

    def fake_browser(self):
        browser=Mock()
        def fresh_context(**kwargs):
            context=Mock()
            page=context.new_page.return_value
            page.url="https://preview.invalid/index.html"
            page.evaluate.return_value=[]
            position=["initial"]
            page.screenshot.side_effect=lambda **kw: position[0].encode()
            def locate(selector):
                loc=Mock()
                target=selector.removeprefix("css=")
                loc.count.return_value=1 if target in ["#"+i for i in IDS] else 5 if target=="section" else 0
                loc.is_visible.return_value=loc.count.return_value>0
                loc.inner_text.return_value=target
                def evaluate(js):
                    if "scrollIntoView" in js:
                        position[0]=target
                        return None
                    return dict(rect=[0,0,500,570],in_viewport=True,border=[dict(width="1px",style="solid",color="rgb(223, 227, 234)")]*4,box_shadow="rgb(170, 170, 170) 0px 1px 3px 0px")
                loc.evaluate.side_effect=evaluate
                return loc
            page.locator.side_effect=locate
            return context
        browser.new_context.side_effect=fresh_context
        return browser

    def test_simulated_renderer_and_capture(self):
        browser=self.fake_browser()
        d=SimpleNamespace(check=lambda files,game,entry,cases: dict(qa_results=renderer.run_cases(browser,lambda r:None,"https://preview.invalid/index.html",cases)),
                          generate=lambda *a: self.fail("Static sweep unexpectedly called a model"))
        state={'log':[]}
        rows=v.capture(d,None,'',dict(targets=[dict(target=0,name=GOAL)]),[],state,bundle(),'index.html',lambda *a:None)
        self.assertEqual(len(rows),6)
        self.assertEqual(state["visual_review_indexes"],list(range(6)))
        for row,ident in zip(rows[1:],IDS):
            self.assertEqual(row["scroll_evidence"]["selector"],"#"+ident)
            self.assertTrue(row["scroll_evidence"]["in_viewport"])
        self.assertEqual(len({r['image'] for r in rows}),6)

    def test_simulated_invalid_scroll_not_success(self):
        cases=[dict(visual=True,steps=[dict(action="scroll",selector="#missing")]),
               dict(visual=True,steps=[dict(action="scroll",selector="section")]),
               dict(steps=[dict(action="scroll",selector="#about")])]
        rows=renderer.run_cases(self.fake_browser(),lambda r:None,"https://preview.invalid/index.html",cases)
        self.assertEqual([r["status"] for r in rows],["UNVERIFIED"]*3)

    @unittest.skipUnless(bool(os.getenv("CHROMIUM_BIN")),"Chromium not installed")
    def test_live_chromium_sweep(self):
        from playwright.sync_api import sync_playwright
        filebundle=bundle()
        def checked(files,game,entry,cases):
            with sync_playwright() as pw:
                return renderer.test_project(pw,files,game=game,entry=entry,cases=cases)
        state={'log':[]}
        d=SimpleNamespace(check=checked,generate=lambda *a: self.fail("Static sweep unexpectedly called a model"))
        rows=v.capture(d,None,'',dict(targets=[dict(target=0,name=GOAL)]),[],state,filebundle,'index.html',lambda *a:None)
        self.assertEqual(len(rows),6)
        self.assertEqual(state['visual_review_indexes'],list(range(6)))
        for row,ident in zip(rows[1:],IDS):
            evidence=row['scroll_evidence']
            self.assertEqual(evidence['selector'],'#'+ident)
            self.assertTrue(evidence['in_viewport'])
            self.assertEqual(evidence['border'][0]['width'],'1px')
            self.assertEqual(evidence['border'][0]['style'],'solid')
            self.assertNotEqual(evidence['box_shadow'],'none')
        self.assertGreaterEqual(len({r['image'] for r in rows}),5)

    @unittest.skipUnless(bool(os.getenv("CHROMIUM_BIN")),"Chromium not installed")
    def test_bad_scroll_not_success(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            result=renderer.test_project(pw,bundle(),entry='index.html',cases=[
                dict(visual=True,steps=[dict(action='scroll',selector='#missing')]),
                dict(visual=True,steps=[dict(action='scroll',selector='section')]),
                dict(steps=[dict(action='scroll',selector='#about')])])
        for row in result['qa_results']:
            self.assertNotIn(row['status'],('CAPTURED','PASS'))

if __name__=='__main__':unittest.main()
