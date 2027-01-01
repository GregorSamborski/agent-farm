"""Generated interaction plans must match observed control types and test real placement."""
import copy
import unittest
from unittest.mock import Mock, patch

import farm_team
import qa_pipeline
import qa_semantics
from qa_baseline import fingerprint

WRONG = "button[id='tower-bar'] button:nth-of-type(1)"
NAME = "[T3] Gameplay"
DETAIL = f'Locator.click: Timeout 3000ms exceeded. waiting for locator("{WRONG}")'


def snapshot():
    blueprint=dict(head="candidate",source="browser",
        controls=[dict(tag="div",selector="#tower-bar"),dict(tag="canvas",selector="#game")],
        visible=[dict(tag="div",id="tower-bar",label=""),dict(tag="button",id="",label="Basic (45)")])
    case=dict(name=NAME,steps=[dict(action="click",selector="#start"),
        dict(action="click",selector=WRONG),dict(action="text",selector="#status",value="Gold: 75")])
    result=dict(name=NAME,status="UNVERIFIED",failure_kind="interaction",detail=DETAIL,
        trace=[dict(step=1,action="click",selector="#start",status="OK"),
               dict(step=2,action="click",selector=WRONG,status="UNVERIFIED")])
    comparison=dict(head="base",suite=fingerprint([case]),checks=[
        dict(name=NAME,before="UNVERIFIED",after="UNVERIFIED",baseline_detail=DETAIL)])
    ticket=dict(task="Start game",status="active",check="Click #start; tower placement from #tower-bar still works.",
        qa_candidate_controls=blueprint,qa_candidate_plan="candidate",ticket_qa=dict(results=[result]),
        qa_comparison=comparison,qa_strategy=dict(action="replan"),qa_recovery=dict(observe=DETAIL),
        qa_test_replans=dict(candidate="candidate",count=1))
    accepted=dict(name="[T2] Idle",steps=[dict(action="visible",selector="#start")])
    state=dict(workspace_head="base",workspace_checkpoint=dict(candidate=dict(body=dict(diff="candidate"))),
        qa_candidate_planning=True,qa_previous=0,qa_cases=[accepted,case],qa_bindings={accepted["name"]:"Idle",NAME:ticket["task"]},
        tickets=[dict(task="Idle",status="done",ticket_qa=dict(results=[dict(name=accepted["name"],status="PASS")])),ticket],
        qa_comparison=comparison,log=[])
    return state


class GroundedInteractions(unittest.TestCase):
    def migrate(self,s):
        return farm_team.migrate_selector_mismatch(s,s["tickets"],s["qa_cases"])

    def test_typed_selector(self):
        t=snapshot()["tickets"][-1]
        b=t["qa_candidate_controls"]
        for sel in (WRONG,'button#tower-bar > button','button[id=tower-bar] button'):
            self.assertIn("candidate evidence shows <div>",qa_pipeline.selector_type_problem(sel,b))
        for sel in ('#tower-bar button','div#tower-bar button','button#tower-bar, #tower-bar button','button#unknown'):
            self.assertFalse(qa_pipeline.selector_type_problem(sel,b))
        self.assertFalse(qa_pipeline.selector_type_problem(WRONG,b,WRONG))
        b["visible"].append(dict(tag="button",id="tower-bar"))
        self.assertFalse(qa_pipeline.selector_type_problem(WRONG,b))

    def test_placement_needs_board_click_and_effect(self):
        s=snapshot(); t=s["tickets"][-1]; c=s["qa_cases"][-1]
        c["steps"][1]["selector"]="#tower-bar button"
        self.assertIn("placement proof incomplete",qa_semantics.suite_problem([c],t))
        c["steps"].insert(2,dict(action="click",selector="#game",x=40,y=50))
        self.assertFalse(qa_semantics.suite_problem([c],t))
        c["steps"][1]["selector"]="div[id='tower-bar'] > button"
        self.assertFalse(qa_semantics.suite_problem([c],t))
        c["steps"][2].pop("x")
        self.assertTrue(qa_semantics.suite_problem([c],t))
        c["steps"][2]["x"]=40
        c["steps"].pop()
        self.assertTrue(qa_semantics.suite_problem([c],t))

    def test_resume_archives_only_invalid_ticket(self):
        s=snapshot(); original=copy.deepcopy(s)
        self.assertTrue(self.migrate(s))
        self.assertEqual(s["qa_cases"],original["qa_cases"])
        self.assertEqual(s["tickets"][0],original["tickets"][0])
        t=s["tickets"][-1]
        self.assertIn("candidate evidence",t["invalid_browser"][NAME])
        self.assertNotIn("qa_recovery",t)
        self.assertEqual(s["qa_plan_changes"][0]["previous_results"],original["tickets"][-1]["ticket_qa"])
        self.assertFalse(self.migrate(s))

    def test_protect_conclusive_and_unrelated_evidence(self):
        for mutation in (
            lambda s:s.update(qa_previous=2),
            lambda s:s["tickets"][-1].update(operator_qa=True),
            lambda s:s["tickets"][-1].update(status="done"),
            lambda s:s["tickets"][-1]["qa_candidate_controls"].update(head="stale"),
            lambda s:s["qa_comparison"]["checks"][0].update(before="PASS"),
            lambda s:s["tickets"][-1]["ticket_qa"]["results"][0].update(status="FAIL"),
            lambda s:s["tickets"][-1]["ticket_qa"]["results"][0]["trace"][1].update(selector="#game"),
            lambda s:s["tickets"][-1]["qa_comparison"].update(suite="different"),
            lambda s:s["tickets"][-1]["qa_candidate_controls"]["visible"].append(dict(id="tower-bar",tag="button")),
        ):
            s=snapshot();mutation(s);before=copy.deepcopy(s)
            self.assertFalse(self.migrate(s));self.assertEqual(s,before)

    def test_healer_does_not_repeat_proven_bad_locator(self):
        s=snapshot(); t=s["tickets"][-1]
        case=s["qa_cases"][-1]; report=dict(issues=[],qa_results=t["ticket_qa"]["results"])
        with patch("qa_guard.recheck_timing",side_effect=AssertionError("Should go to planner")):
            self.assertIs(qa_pipeline.heal(Mock(),s,[case],report,{},"index.html",Mock(),scoped=True,ticket=t),report)


if __name__=="__main__":
    unittest.main()
