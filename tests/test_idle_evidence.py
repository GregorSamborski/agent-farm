"""Sampled stability checks on the actual renderer with a fake Playwright page."""
import unittest
from unittest.mock import Mock
import automatic_qa as qa
import renderer

def run(action="unchanged_canvas", transient=False, click_change=False, anchor=0,
        hidden=False, include_hidden=False, empty=False, reveal=False, missing=False):
    browser=Mock()
    page=browser.new_context.return_value.new_page.return_value
    page.url="https://preview.invalid/index.html"
    page.screenshot.return_value=b"frame"
    page.evaluate.return_value=None
    loc=page.locator.return_value
    loc.count.return_value=0 if missing else 1
    state=[0,0]
    def wait(ms):
        state[0]+=ms
    page.wait_for_timeout.side_effect=wait
    def value():
        return state[1]+int(transient and 300<=state[0]<600)
    loc.evaluate.side_effect=lambda *args:[value(),True]
    loc.is_visible.side_effect=lambda:not hidden or (reveal and state[0]>=300)
    loc.inner_text.side_effect=lambda:str(value())
    loc.text_content.side_effect=lambda:"" if empty else str(value())
    loc.click.side_effect=lambda **kw:state.__setitem__(1,int(click_change))
    steps=[dict(action="wait",value="2000"),dict(action="click",selector="#board"),
           dict(action=action,selector="#board",before_step=anchor,**({"include_hidden":True} if include_hidden else {}))]
    case=dict(name="Idle state",steps=steps)
    qa.Case.model_validate(case)
    return renderer.run_cases(browser,lambda _:None,page.url,[case])[0]

class Idle(unittest.TestCase):
    def test_idle(self):
        for action in ("unchanged_text","unchanged_canvas"):
            row=run(action)
            self.assertEqual(row["status"],"PASS",row)
            self.assertGreater(row["trace"][-1]["samples"],2)
            self.assertFalse(row["trace"][-1]["changed"])

    def test_transient_change_and_click(self):
        for action in ("unchanged_text","unchanged_canvas"):
            self.assertEqual(run(action,transient=True)["status"],"FAIL")
            self.assertEqual(run(action,click_change=True)["status"],"FAIL")
            self.assertEqual(run(action,transient=True,anchor=2)["status"],"PASS")
            self.assertEqual(run(action,click_change=True,anchor=2)["status"],"FAIL")

    def test_hidden_dom_text(self):
        opts=dict(action="unchanged_text",hidden=True,include_hidden=True)
        row=run(**opts)
        self.assertEqual(row["status"],"PASS",row)
        self.assertFalse(row["trace"][-1]["visible"])
        self.assertEqual(row["trace"][-1]["source"],"DOM text and visibility")
        for extra in (dict(transient=True),dict(click_change=True),dict(reveal=True)):
            self.assertEqual(run(**opts,**extra)["status"],"FAIL")
        for extra in (dict(empty=True),dict(missing=True)):
            self.assertEqual(run(**opts,**extra)["status"],"UNVERIFIED")
        self.assertEqual(run(action="unchanged_text",hidden=True)["status"],"UNVERIFIED")
        with self.assertRaises(ValueError):
            qa.Item(action="visible",selector="#board",include_hidden=True)

    def test_no_vacuous_checks(self):
        assertion=dict(action="unchanged_canvas",selector="#board")
        wait=dict(action="wait",value="100")
        for steps in ([assertion],[dict(wait,value="0"),assertion],
                      [wait,dict(assertion,timeout_ms=500)],[wait,dict(assertion,value="same")],
                      [dict(action="css",selector="#status",value="textContent=Ready")]):
            with self.assertRaises(ValueError):
                qa.Case.model_validate(dict(name="Bad assertion",steps=steps))
