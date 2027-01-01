"""Action-relative browser evidence and original single-ticket acceptance."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import automatic_qa as auto
import farm_team
import qa_baseline
import renderer
import specialists
import ticket_qa as qa

URL="https://preview.invalid/index.html"


def scenario():
    return dict(name="Status after reset",steps=[
        dict(action="click",selector="#begin"),
        dict(action="click",selector="#reset"),
        dict(action="changed_text",selector="#status")])


def browser_result(case, broken=False):
    browser=Mock()
    page=browser.new_context.return_value.new_page.return_value
    page.url=URL
    page.evaluate.return_value=None
    page.screenshot.return_value=b"frame"
    status=["ready"]
    locators={key:Mock() for key in ("#begin","#reset","#status")}
    for loc in locators.values():
        loc.count.return_value=1
        loc.is_visible.return_value=True
    locators["#begin"].click.side_effect=lambda **kw:status.__setitem__(0,"running")
    if not broken:
        locators["#reset"].click.side_effect=lambda **kw:status.__setitem__(0,"ready")
    locators["#status"].inner_text.side_effect=lambda:status[0]
    page.locator.side_effect=lambda s:locators.get(s.removeprefix("css="),Mock())
    return renderer.run_cases(browser,lambda _:None,URL,[case])[0]


class References(unittest.TestCase):
    def test_explicit_anchor_legacy_and_broken_reset(self):
        case=scenario()
        row=browser_result(case)
        self.assertEqual(row["status"],"FAIL",row)
        self.assertEqual(row["trace"][-1]["action_comparison"],
                         dict(before_step=2,changed=True,fresh_page_changed=False))
        case["steps"][-1]["before_step"]=2
        auto.Case.model_validate(case)
        self.assertEqual(browser_result(case)["status"],"PASS")
        self.assertEqual(browser_result(case,broken=True)["status"],"FAIL")

    def test_invalid_reference(self):
        for ref in (True,3,4,-1,"2"):
            case=scenario()
            case["steps"][-1]["before_step"]=ref
            with self.subTest(ref=ref),self.assertRaises(ValueError):
                auto.Case.model_validate(case)
        case=scenario()
        case["steps"][1]=dict(action="visible",selector="#status")
        case["steps"][-1]["before_step"]=2
        with self.assertRaises(ValueError):auto.Case.model_validate(case)

    def test_reference_repair_and_guards(self):
        for guard in ("none","saved","operator","unconfirmed","regression","wrong_intent","proven"):
            with self.subTest(guard=guard):
                case=scenario()
                if guard=="wrong_intent":case["name"]="Initial page status"
                row=browser_result(case)
                detail=row["detail"]
                cases=[case]
                t=dict(task="Reset",check="Reset game",reproductions=[
                    dict(name=case["name"],confirmed=True,first=detail,second=detail,
                         action_comparison=row["trace"][-1]["action_comparison"])],
                    qa_comparison=dict(head="head",suite=qa_baseline.fingerprint(cases),
                         checks=[dict(name=case["name"],transition="FAIL_TO_FAIL",before="FAIL")]))
                state=dict(log=[],workspace_head="head",qa_cases=cases,qa_bindings={case["name"]:"Reset"},
                           workspace_checkpoint=dict(candidate=dict(body=dict(diff="candidate"))))
                if guard=="saved":state["qa_previous"]=1
                if guard=="operator":t["operator_qa"]="Keep"
                if guard=="unconfirmed":t["reproductions"][0].pop("action_comparison")
                if guard=="regression":t["qa_comparison"]["checks"][0]["transition"]="PASS_TO_FAIL"
                verdict=SimpleNamespace(proven=guard=="proven",before_step=2)
                before=copy.deepcopy(cases)
                ok=qa.repair_change_reference(state,t,cases,case,row,verdict)
                self.assertEqual(ok,guard=="none")
                if ok:
                    self.assertEqual(cases[0]["steps"][-1]["before_step"],2)
                    self.assertEqual(row["status"],"FAIL")
                    self.assertEqual(browser_result(cases[0])["status"],"PASS")
                    self.assertFalse(qa.repair_change_reference(state,t,cases,cases[0],row,verdict))
                else:self.assertEqual(cases,before)

    def test_reproduction_retains_only_consistent_anchor(self):
        case=scenario()
        row=browser_result(case)
        for consistent in (True,False):
            state=dict(log=[])
            other=copy.deepcopy(row)
            if not consistent:other["trace"][-1]["action_comparison"]["changed"]=False
            with patch.object(auto,"run_browser",return_value=dict(qa_results=[other])):
                specialists.confirm(SimpleNamespace(qa_model="qa",game=False),state,[case],
                    dict(qa_results=[copy.deepcopy(row)]),{},"index.html",Mock())
            self.assertEqual("action_comparison" in state["qa_rechecks"][0],consistent)

    def test_original_contract_is_pinned_without_rewriting_ticket_identity(self):
        b=SimpleNamespace(autonomy=True,cards=[],prompt="Show a Start button and start only on click.")
        t=dict(task="Hide overlay",check="Restart works",kind="EDIT")
        state=dict(log=[])
        self.assertTrue(farm_team.pin_user_contract(b,state,[t]))
        self.assertEqual(t["user_contract"],b.prompt)
        self.assertEqual(t["check"],"Restart works")
        self.assertEqual(t["task"],"Hide overlay")
        self.assertFalse(farm_team.pin_user_contract(b,state,[t]))
        self.assertFalse(farm_team.pin_user_contract(b,state,[t,{}]))
