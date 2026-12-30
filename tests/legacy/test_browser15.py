import os,unittest
import automatic_qa as qa

def case(steps):
    return qa.Case(name="Test shop",steps=steps).model_dump(exclude_defaults=True)

class Browser(unittest.TestCase):
    def test_bounds(self):
        for a in ('click','select','hover'):
            with self.assertRaises(ValueError):case([dict(action=a,selector="#buy",value="red")])
        with self.assertRaises(ValueError):
            case([dict(action="wait",value="10000"),dict(action="visible",selector="#buy",timeout_ms=40000)])
        self.assertEqual(qa.wait_budget([case([dict(action="visible",selector="#buy",timeout_ms=600)])]),600)
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_timing_and_failure(self):
        import renderer
        from playwright.sync_api import sync_playwright
        files=dict()
        files["index.html"]="""<select id="type"><option value="basic">Basic</option><option value="ice">Ice</option></select>
        <input type="checkbox" checked id="mode">
        <p id="gold">Gold 100</p><p id="lost" hidden>Lost</p>
        <button id="buy" onclick="this.disabled=true;setTimeout(()=>document.querySelector('#gold').textContent='Gold 50',400)">Buy</button>"""
        files.update({"style.css":"","app.js":""})
        tests=[case([dict(action="select",selector="#type",value="ice"),
            dict(action="value",selector="#type",value="ice"),dict(action="checked",selector="#mode"),
            dict(action="hidden",selector="#lost"),dict(action="hover",selector="#buy"),
            dict(action="enabled",selector="#buy"),dict(action="click",selector="#buy"),
            dict(action="disabled",selector="#buy"),dict(action="exact_text",selector="#gold",value="Gold 50",timeout_ms=2000)]),
            case([dict(action="text",selector="#gold",value="10",timeout_ms=250)]),
            case([dict(action="hidden",selector="#typo")])]
        with sync_playwright() as pw:
            report=renderer.test_project(pw,files,cases=tests)
        state=dict(qa_cases=tests)
        errors=qa.results(state,report)
        self.assertEqual(len(errors),2,errors)
        self.assertEqual(state["qa_results"][0]["trace"][-1]["observed"],"Gold 50")
        self.assertEqual(state["qa_results"][1]["trace"][-1]["status"],"FAIL")
        self.assertEqual(len(state["qa_failure_frames"]),2)
        self.assertNotIn("failure_image",str(report["qa_results"]))
