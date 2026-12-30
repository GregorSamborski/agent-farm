"""Small clock tests. Set CHROMIUM_BIN to include a real offline page."""
import os
import unittest
from unittest.mock import MagicMock,call
import automatic_qa as qa
import qa_clock
import renderer
import visual_qa
import qa_baseline

def advance(ms):
    return dict(action="advance",value=ms)

goal=dict(action="visible",selector="#game")

def case(*steps):
    return dict(name="Clock check",steps=list(steps))

class ClockTests(unittest.TestCase):
    def setUp(self):
        self.browser=MagicMock()
        self.page=self.browser.new_context.return_value.new_page.return_value
        self.page.url="http://local/"
        self.loc=self.page.locator.return_value
        self.loc.count.return_value=1
        self.loc.is_visible.return_value=True
        self.loc.inner_text.return_value="Wave 2"
        self.page.screenshot.return_value=b"frame"

    def run_case(self,c):
        return renderer.run_cases(self.browser,None,"http://local/",[c])[0]

    def test_validate(self):
        self.assertEqual(qa.Item.model_validate(advance("60s")).value,"60000")
        self.assertEqual(qa.Item.model_validate(advance(1800000)).value,"1800000")
        for value in (0,-1,"1.2s",True,"30 minutes",1800001):
            with self.assertRaises(ValueError):qa.Item.model_validate(advance(value))
        for key,val in (("timeout_ms",12),("selector","#game"),("x",20)):
            with self.assertRaises(ValueError):qa.Item.model_validate(dict(advance(100),**{key:val}))

    def test_bounds(self):
        with self.assertRaises(ValueError):qa.Case.model_validate(case(advance(1)))
        with self.assertRaises(ValueError):qa.Case.model_validate(case(advance(1800000),advance(1),goal))
        row=self.run_case(case(advance("1800001"),goal))
        self.assertEqual(row["status"],"UNVERIFIED")
        self.page.clock.install.assert_not_called()

    def test_separate_batches(self):
        a,b=case(goal),case(advance(10000),goal)
        self.assertEqual(qa.batches([a,a,b,b,a]),[[a,a],[b],[b],[a]])
        self.assertNotEqual(qa_baseline.fingerprint(a),qa_baseline.fingerprint(b))

    def test_virtual(self):
        row=self.run_case(case(advance("2500"),goal))
        self.assertEqual(row["status"],"PASS")
        self.assertEqual(row["virtual_ms"],2650)
        self.assertEqual(self.page.clock.run_for.call_args_list,[call(150),call(1000),call(1000),call(500)])
        self.page.clock.fast_forward.assert_not_called()
        self.page.wait_for_timeout.assert_not_called()
        names=[c[0] for c in self.page.mock_calls]
        self.assertLess(names.index("clock.install"),names.index("clock.pause_at"))
        self.assertLess(names.index("clock.pause_at"),names.index("goto"))

    def test_real_wait(self):
        row=self.run_case(case(dict(action="wait",value="500"),goal))
        self.assertEqual(row["status"],"PASS")
        self.assertNotIn("virtual_ms",row)
        self.page.clock.install.assert_not_called()
        self.page.wait_for_timeout.assert_any_call(500)

    def test_poll(self):
        self.loc.is_visible.side_effect=[False,False,True]
        row=self.run_case(case(advance(100),dict(goal,timeout_ms=170)))
        self.assertEqual(row["status"],"PASS")
        self.assertEqual(row["virtual_ms"],420)

    def test_wrong_outcome(self):
        row=self.run_case(case(advance(500),dict(action="text",selector="#status",value="Wave 20",timeout_ms=150)))
        self.assertEqual(row["status"],"FAIL")
        self.assertEqual(row["virtual_ms"],800)

    def test_visual(self):
        sequence=visual_qa.Sequence.model_validate(dict(steps=[advance(500)]))
        row=self.run_case(dict(visual=True,**sequence.model_dump()))
        self.assertEqual(row["status"],"CAPTURED")
        self.assertEqual([x["virtual_ms"] for x in row["frames"]],[150,650])

    def test_clock_error(self):
        self.page.clock.run_for.side_effect=RuntimeError("clock unavailable")
        self.assertEqual(self.run_case(case(advance(100),goal))["status"],"UNVERIFIED")
        self.browser.new_context.return_value.close.assert_called_once()

    def test_wall_limit(self):
        sim=qa_clock.Simulation(self.page,[advance(100)],0)
        with self.assertRaises(TimeoutError):sim.advance(100)
        self.page.clock.run_for.assert_not_called()

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_live(self):
        from playwright.sync_api import sync_playwright
        html="""<p id="status">start</p><script>
        let frames=0, ticks=0;
        setInterval(()=>ticks++,1000);
        function update(){frames++;if(frames>=120 && ticks>=2)document.querySelector('#status').textContent='ready';requestAnimationFrame(update)}
        requestAnimationFrame(update);</script>"""
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM_BIN"])
            try:
                rows=renderer.run_cases(browser,lambda r:r.fulfill(body=html,content_type="text/html"),
                    "http://local.test/",[case(advance("2100"),dict(action="exact_text",selector="#status",value="ready"))])
                self.assertEqual(rows[0]["status"],"PASS",rows[0].get("detail"))
            finally:browser.close()
