"""Regression: generated QA must not invent an absolute counter for a relative idle contract."""
import copy
import unittest
import qa_semantics as sem
import farm_team
from qa_baseline import fingerprint

def snapshot():
    name="[T2] Idle"
    ticket=dict(task="Keep the game fully idle until Start Game is clicked",
        check="Load the page and wait 2 seconds without clicking #begin: no enemies move on the 640x480 canvas, the #hud wave/enemies/countdown values stay constant, and clicking the canvas places no tower and does not change gold.",
        status="active",owner="dev")
    value="Wave: 1 | Enemies: 0 | Next wave: 15s | Gold: 120"
    observed="Wave: 1 | Enemies: 0 | Next wave: 0s | Gold: 120"
    steps=[dict(action="wait",value="2000"),dict(action="unchanged_canvas",selector="#board"),
        dict(action="unchanged_text",selector="#hud"),dict(action="click",selector="#board"),
        dict(action="unchanged_canvas",selector="#board"),dict(action="unchanged_text",selector="#hud"),
        dict(action="text",selector="#hud",value=value),dict(action="visible",selector="#begin")]
    case=dict(name=name,steps=steps)
    trace=[]
    for i,step in enumerate(steps[:7],1):
        row=dict(step=i,action=step["action"],selector=step.get("selector",""),status="OK",ms=2001)
        if step["action"] in sem.STABILITY:row.update(samples=20,changed=False,matched=1,sampled_text=observed)
        trace.append(row)
    trace[-1].update(status="FAIL",matched=1,observed=observed)
    row=dict(name=name,status="FAIL",detail=f"text #hud expected {value}, observed {observed}",trace=trace)
    comparison=dict(head="base",suite=fingerprint([case]),checks=[
        dict(name=name,before="UNVERIFIED",after="FAIL",failure_kind="assertion")])
    ticket.update(ticket_qa=dict(results=[row]),qa_comparison=comparison,
        qa_strategy={"action":"delegate_plan"},qa_recovery={"replan":"bad advice"})
    s=dict(workspace_head="base",qa_candidate_planning=True,qa_previous=0,
           qa_bindings={name:ticket["task"]},qa_cases=[case],tickets=[ticket],log=[],qa_comparison=comparison)
    return s

class RelativeIdle(unittest.TestCase):
    def migrate(self,s):
        return farm_team.migrate_relative_literal(s,s["tickets"],s["qa_cases"])

    def test_only_unsupported_literal_changes(self):
        s=snapshot(); original=copy.deepcopy(s["qa_cases"][0])
        self.assertIn("invented absolute",sem.case_problem(original,s["tickets"][0]))
        self.assertTrue(self.migrate(s))
        self.assertEqual(s["qa_cases"][0]["steps"],original["steps"][:6]+original["steps"][7:])
        self.assertEqual(s["qa_plan_changes"][0]["before"],original)
        self.assertNotIn("qa_strategy",s["tickets"][0])
        self.assertFalse(self.migrate(s))

    def test_protect_product_and_operator(self):
        for mutation in (
            lambda s:s.update(qa_previous=1),
            lambda s:s.update(prompt="Keep the initial timer 15s"),
            lambda s:s["tickets"][0].update(operator_qa=True),
            lambda s:s["tickets"][0].update(status="done"),
            lambda s:s["tickets"][0].update(check=s["tickets"][0]["check"]+" The countdown must be 15s."),
            lambda s:s["qa_comparison"]["checks"][0].update(before="PASS"),
            lambda s:s["tickets"][0]["ticket_qa"]["results"][0]["trace"][2].update(changed=True),
            lambda s:s["tickets"][0]["ticket_qa"]["results"][0]["trace"].pop(3),
            lambda s:s["tickets"][0]["ticket_qa"]["results"][0].update(detail="Different error"),
        ):
            s=snapshot();mutation(s);before=copy.deepcopy(s)
            self.assertFalse(self.migrate(s));self.assertEqual(s,before)

    def test_current_browser_trace_not_hallucinated(self):
        s=snapshot(); row=copy.deepcopy(s["tickets"][0]["ticket_qa"]["results"][0])
        self.assertTrue(self.migrate(s))
        case=s["qa_cases"][0];t=s["tickets"][0]
        row.update(status="PASS")
        row["trace"][-1]=dict(step=7,action="visible",selector="#begin",status="OK")
        self.assertTrue(sem.idle_trace_proves(case,t,row))
        for mutate in (lambda r:r["trace"][2].update(sampled_text="Ready"),
                       lambda r:r["trace"][0].update(ms=250),
                       lambda r:r["trace"][3].update(status="UNVERIFIED"),
                       lambda r:r["trace"][5].update(changed=True)):
            bad=copy.deepcopy(row);mutate(bad)
            self.assertFalse(sem.idle_trace_proves(case,t,bad))
        import review_guard
        from unittest.mock import Mock,patch
        s["qa_results"]=[row]
        with patch.object(review_guard,"coverage",side_effect=AssertionError("Already measured")):
            self.assertEqual(review_guard.audit(Mock(),s,Mock()),[])
