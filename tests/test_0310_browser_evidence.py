"""Collection regressions and conservative recovery routing (no model calls)."""
import base64
import os
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import renderer
import qa_decision as decision
import ticket_qa as tq
import automatic_qa as auto
import recovery

URL = "https://preview.invalid/index.html"
SELECTOR = "#team .team-member.card"


def browser_with_cards(styles, visibility=None):
    """Model Playwright strict mode, including actions against repeated buttons."""
    browser=Mock()
    page=browser.new_context.return_value.new_page.return_value
    page.url=URL
    page.screenshot.return_value=b"frame"
    cards=Mock()
    cards.count.return_value=len(styles)
    cards.is_visible.side_effect=RuntimeError("Locator.is_visible: strict mode violation")
    cards.click.side_effect=RuntimeError("Locator.click: strict mode violation")
    nodes=[]
    for i,style in enumerate(styles):
        item=Mock()
        item.is_visible.return_value=True if visibility is None else visibility[i]
        item.evaluate.return_value=style
        nodes.append(item)
    cards.nth.side_effect=lambda i:nodes[i]
    if len(nodes)==1:
        cards.is_visible.side_effect=None
        cards.is_visible.return_value=nodes[0].is_visible.return_value
        cards.evaluate.return_value=styles[0]
    body=Mock()
    body.inner_text.return_value="Team"
    page.locator.side_effect=lambda s:cards if s=="css="+SELECTOR else body
    return browser,cards


def case(*steps):
    return dict(name="[T2] Cards",steps=list(steps))


def step(action,value=""):
    return dict(action=action,selector=SELECTOR,value=value)


def run(browser,*cases):
    return renderer.run_cases(browser,lambda _:None,URL,list(cases))


class Collections(unittest.TestCase):
    def test_log_reproduction(self):
        browser,cards=browser_with_cards(["block"]*4)
        checks=case(step("visible"),step("css","display=block"))
        row=run(browser,checks)[0]
        self.assertEqual(row["status"],"PASS",row)
        self.assertEqual([(t["matched"],t["checked"]) for t in row["trace"]],[(4,4),(4,4)])
        self.assertEqual(cards.nth.call_count,8)

    def test_one_incorrect_card_is_a_failure(self):
        browser,_=browser_with_cards(["block","block","flex","block"])
        row=run(browser,case(step("css","display=block")))[0]
        self.assertEqual(decision.kind(row),"assertion")
        self.assertEqual(row["trace"][-1]["failed_match"],3)
        self.assertIn("flex",row["detail"])

    def test_empty_and_hidden_collections_do_not_pass(self):
        for styles,visible in [([],[]),(["block"]*4,[True,True,True,False])]:
            browser,_=browser_with_cards(styles,visible)
            row=run(browser,case(step("visible")))[0]
            self.assertEqual(row["status"],"FAIL",row)
        browser,_=browser_with_cards(["block"]*2,[False,False])
        self.assertEqual(run(browser,case(step("hidden")))[0]["status"],"PASS")

    def test_interaction_and_scalar_stay_strict(self):
        browser,cards=browser_with_cards(["block"]*4)
        rows=run(browser,case(step("click"),step("visible")),case(step("text","Team")))
        self.assertEqual([decision.kind(r) for r in rows],["test","test"])
        self.assertTrue(decision.repairable(rows[0]))
        self.assertFalse(decision.repairable(rows[1]))
        cards.nth.assert_not_called()

    def test_bounded_collection(self):
        browser,cards=browser_with_cards(["block"]*65)
        row=run(browser,case(step("visible")))[0]
        self.assertEqual(decision.kind(row),"inconclusive")
        cards.nth.assert_not_called()

    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Set CHROMIUM_BIN for real offline Chromium")
    def test_live_chromium(self):
        from playwright.sync_api import sync_playwright
        html='<html><body><section id="team">'+''.join(
            '<article class="team-member card">Miner</article>' for _ in range(4))+'</section></body></html>'
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["CHROMIUM_BIN"],args=["--no-sandbox"])
            try:
                rows=renderer.run_cases(browser,lambda r:r.fulfill(status=200,content_type="text/html",body=html),URL,[
                    case(step("visible"),step("css","display=block")),case(step("css","display=flex")),
                    case(step("click"),step("visible"))])
            finally:browser.close()
        self.assertEqual([r["status"] for r in rows],["PASS","FAIL","UNVERIFIED"])
        self.assertEqual(rows[0]["trace"][0]["matched"],4)


class Routing(unittest.TestCase):
    def setUp(self):
        self.case=case(step("text","Team"))
        self.ticket=dict(task="Cards",check="Show team")
        self.state=dict(log=[],qa_cases=[self.case],qa_bindings={self.case["name"]:"Cards"},
                        workspace_checkpoint={"candidate":{"body":{"diff":"candidate"}}})
        self.b=SimpleNamespace(autonomy=True)
        self.bad=dict(status="UNVERIFIED",failure_kind="test",detail="text requires one match, found 4")

    def classify(self,row):
        tq.classify(self.b,self.state,self.ticket,[self.case],dict(qa_results=[row]),lambda *a:None,False)

    def test_invalid_new_test_is_not_replayed(self):
        with self.assertRaises(tq.BrowserTestError) as exc:
            self.classify(self.bad)
        self.assertIn(self.case["name"],self.ticket["invalid_browser"])
        self.assertEqual(self.state["qa_owner"],"QA")
        self.assertFalse(decision.repeatable([self.bad],1))
        with patch.dict("sys.modules",{"developer":Mock(),"delegation":Mock(),
                                       "external_models":Mock(),"visual_qa":Mock()}):
            args=(self.b,self.state,self.ticket,2,exc.exception,lambda *a:None,3,"",[])
            self.assertTrue(recovery.qa_decision(*args))
            self.assertEqual(self.ticket["qa_strategy"]["action"],"replan")
            self.assertFalse(recovery.qa_decision(*args))


    def test_previous_pass_or_saved_case_is_protected(self):
        self.ticket["qa_comparison"]=dict(checks=[dict(name=self.case["name"],before="PASS")])
        with self.assertRaises(tq.Blocked) as exc:self.classify(self.bad)
        self.assertNotIsInstance(exc.exception,tq.RetryQA)
        self.assertNotIn("invalid_browser",self.ticket)
        self.ticket.pop("qa_comparison")
        self.state["qa_previous"]=1
        with self.assertRaises(tq.Blocked) as exc:self.classify(self.bad)
        self.assertNotIsInstance(exc.exception,tq.RetryQA)

    def test_incomplete_retries_once_without_models(self):
        row=dict(status="UNVERIFIED",detail="Browser time budget exceeded")
        with self.assertRaises(tq.RetryQA) as exc:self.classify(row)
        # No model dependencies are needed for a deterministic observe retry.
        with patch.dict("sys.modules",{"developer":Mock(),"delegation":Mock(),
                                       "external_models":Mock(),"visual_qa":Mock()}):
            args=(self.b,self.state,self.ticket,2,exc.exception,lambda *a:None,3,"",[])
            self.assertTrue(recovery.qa_decision(*args))
            self.assertFalse(recovery.qa_decision(*args))

    def test_inconsistent_failure_stops(self):
        row=dict(status="UNVERIFIED",failure_kind="inconsistent",detail="Failure not reproduced")
        with self.assertRaises(tq.Blocked) as exc:self.classify(row)
        self.assertNotIsInstance(exc.exception,tq.RetryQA)

    def test_changed_mismatch_can_be_disputed_not_accepted(self):
        self.b.qa_model="qa"
        self.b.manager="foreman"
        self.b.prompt="Team"
        self.b.model_copy=lambda **_:self.b
        self.ticket["qa_comparison"]=dict(checks=[dict(name=self.case["name"],transition="CHANGED_FAILURE")])
        verdict=SimpleNamespace(checks=[SimpleNamespace(proven=False,reason="Test invented CSS value")])
        with patch.dict("sys.modules",{"review_guard":SimpleNamespace(coverage=lambda *a:verdict)}):
            with self.assertRaises(tq.DisputedTest):
                tq.classify(self.b,self.state,self.ticket,[self.case],
                    dict(qa_results=[dict(status="FAIL")],qa_transitions=["CHANGED_FAILURE"]),lambda *a:None,False)

    def test_category_persisted_and_mismatch_never_replayable(self):
        mismatch=dict(status="FAIL",detail="wrong CSS",trace=[dict(matched=4,failed_match=3)])
        auto.results(self.state,dict(qa_results=[mismatch]))
        self.assertEqual(self.state["qa_results"][0]["failure_kind"],"assertion")
        self.assertFalse(decision.repeatable([mismatch],1))


if __name__=="__main__":
    unittest.main()
