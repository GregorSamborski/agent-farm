"""Selector syntax belongs to Chromium; QA repair is candidate scoped."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import automatic_qa as auto
import qa_css
import qa_decision
import renderer
import recovery
import review_guard
import ticket_qa as tq

URL="https://preview.invalid/index.html"
LINK='footer a[href="https://gregorsamborski.pl"]'


def case(selector, name="Owner link"):
    return dict(name=name,steps=[dict(action="visible",selector=selector)])


def fake_browser(error=None):
    browser=Mock()
    page=browser.new_context.return_value.new_page.return_value
    page.url=URL
    page.evaluate.return_value=error
    page.screenshot.return_value=b"frame"
    node=page.locator.return_value
    node.count.return_value=1
    node.is_visible.return_value=True
    node.inner_text.return_value="Owner"
    return browser,page


class Selectors(unittest.TestCase):
    def test_standard_css_is_not_rewritten(self):
        for selector in [LINK,"main > article:nth-child(2) + article",":is(header, footer) a",
                         "[aria-current='page']",":has(> a[href^='https:'])",
                         "main, footer",r"#name\:value", "x[data-value='two words']"]:
            self.assertEqual(auto.Item(action="visible",selector=selector).selector,selector)
        self.assertEqual(qa_css.normalize(" css="+LINK+" "),LINK)
        with self.assertRaises(ValueError):qa_css.normalize("a"*513)
        with self.assertRaises(ValueError):qa_css.normalize("")

    def test_link_pass_and_css_is_data(self):
        browser,page=fake_browser()
        rows=renderer.run_cases(browser,lambda _:None,URL,[case(LINK)])
        self.assertEqual(rows[0]["status"],"PASS",rows)
        code,argument=page.evaluate.call_args.args
        self.assertEqual(argument,LINK)
        self.assertNotIn(LINK,code)
        self.assertIn("document.querySelector",code)
        page.locator.assert_any_call("css="+LINK)

    def test_browser_reports_invalid_css_before_locator_execution(self):
        bad="a >> text=Owner"
        browser,page=fake_browser("Failed to execute querySelector: invalid selector")
        row=renderer.run_cases(browser,lambda _:None,URL,[case(bad)])[0]
        self.assertEqual(qa_decision.kind(row),"test",row)
        self.assertEqual(row["rejected_selector"],bad)
        self.assertEqual(row["error_code"],"selector_syntax")
        self.assertEqual(auto.Item(action="visible",selector=bad).selector,bad)
        self.assertNotIn(("css="+bad,),[c.args for c in page.locator.call_args_list])

    def test_missing_valid_selector_is_not_syntax_failure(self):
        browser,page=fake_browser()
        page.locator.return_value.count.return_value=0
        row=renderer.run_cases(browser,lambda _:None,URL,[case(LINK)])[0]
        self.assertEqual(row["status"],"FAIL",row)
        self.assertNotIn("rejected_selector",row)

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Set CHROMIUM_BIN for real offline Chromium")
    def test_live_chromium(self):
        from playwright.sync_api import sync_playwright
        html='<html><body><footer><a href="https://gregorsamborski.pl">Owner</a></footer></body></html>'
        selectors=[LINK,"footer a:first-child, .absent","footer:has(a)", "footer a[href='https://wrong.example']",
                   "a >> text=Owner"]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM_BIN"],args=["--no-sandbox"])
            try:
                rows=renderer.run_cases(browser,lambda r:r.fulfill(status=200,content_type="text/html",body=html),URL,
                                        [case(s) for s in selectors])
            finally:browser.close()
        self.assertEqual([r["status"] for r in rows],["PASS","PASS","PASS","FAIL","UNVERIFIED"])
        self.assertEqual(rows[-1]["error_code"],"selector_syntax")


class Replanning(unittest.TestCase):
    def setUp(self):
        self.c=case("body")
        self.t=dict(task="Owner",check="Owner link")
        self.state=dict(log=[],qa_cases=[self.c],qa_bindings={self.c["name"]:"Owner"},
                        tickets=[self.t],workspace_checkpoint={"candidate":{"body":{"diff":"one"}}})
        self.b=SimpleNamespace(prompt="Owner",qa_model="qa",autonomy=True,model_copy=lambda **k:None)

    def test_coverage_audit_preserves_browser_observation_and_routes(self):
        self.state["qa_results"]=[dict(name=self.c["name"],status="PASS",detail="Browser assertions passed")]
        verdict=SimpleNamespace(checks=[SimpleNamespace(proven=False,reason="Body does not prove footer link")])
        with patch.object(review_guard,"coverage",return_value=verdict):
            weak=review_guard.audit(self.b,self.state,lambda *a:None)
        row=self.state["qa_results"][0]
        self.assertEqual(row["browser_status"],"PASS")
        self.assertEqual(row["failure_kind"],"coverage")
        with self.assertRaises(tq.BrowserTestError) as error:
            tq.coverage_gap(self.state,self.t,[self.c],[row],weak)
        self.assertEqual(self.t["invalid_browser"][self.c["name"]],"Body does not prove footer link")
        self.assertEqual(tq.rejected_scenarios(self.state,self.t)[0]["case"],self.c)
        with patch.dict("sys.modules",developer=Mock(),delegation=Mock(),external_models=Mock(),visual_qa=Mock()):
            args=(self.b,self.state,self.t,1,error.exception,lambda *a:None,3,"",[])
            self.assertTrue(recovery.qa_decision(*args))
            self.assertFalse(recovery.qa_decision(*args))
        self.state["workspace_checkpoint"]["candidate"]["body"]["diff"]="two"
        self.assertEqual(tq.rejected_scenarios(self.state,self.t),[])

    def test_saved_regression_never_replanned_by_coverage_audit(self):
        self.state["qa_previous"]=1
        row=dict(status="UNVERIFIED",failure_kind="coverage",detail="not enough")
        with self.assertRaises(tq.Blocked) as error:
            tq.coverage_gap(self.state,self.t,[self.c],[row],["not enough"])
        self.assertNotIsInstance(error.exception,tq.RetryQA)
        self.assertNotIn("invalid_browser",self.t)

    def test_bounded_replan_does_not_repeat_invalid_selector(self):
        from base64 import b64encode
        bad="a >> text=Owner"
        c=case(bad,name=self.c["name"])
        self.state["qa_cases"][:]=[c]
        row=dict(status="UNVERIFIED",failure_kind="test",detail="Invalid CSS selector",
                 error_code="selector_syntax",rejected_selector=bad)
        with self.assertRaises(tq.BrowserTestError):
            tq.reject_scenarios(self.state,self.t,[(c,row)])
        self.assertEqual(tq.rejected_scenarios(self.state,self.t)[0]["rejected_selector"],bad)
        self.b.manager=""
        self.b.model="dev"
        self.b.delegation=False
        bundle={"index.html":dict(data=b64encode(b"<footer><a>Owner</a></footer>").decode())}
        repeated=dict(cases=[dict(name=c["name"],steps=[dict(action="wait",value="100"),*c["steps"]])])
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=lambda *a:json.dumps(repeated))):
            with self.assertRaises(tq.Blocked) as exc:
                tq.prepare_cases(self.b,self.state,self.t,1,self.state["qa_cases"],bundle,"index.html",lambda *a:None)
        self.assertIn("repeated a rejected",str(exc.exception))
        self.assertEqual(self.state["qa_cases"],[c])


if __name__=="__main__":
    unittest.main()
