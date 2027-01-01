"""Generated idle QA can observe a hidden counter without accepting invisible evidence."""
import copy
import unittest
import farm_team
from qa_baseline import fingerprint

def snapshot():
    name="[T2] Idle"
    ticket=dict(task="Remain idle until Start",check="Wait 2 seconds without clicking Start: status stays constant and clicking the canvas does not change it",status="active")
    case=dict(name=name,steps=[
        dict(action="wait",value="2000"),dict(action="unchanged_text",selector="#status"),
        dict(action="click",selector="#game"),dict(action="unchanged_text",selector="#status")])
    detail="Element not visible: #status"
    comparison=dict(head="base",suite=fingerprint([case]),checks=[
        dict(name=name,before="UNVERIFIED",after="UNVERIFIED",baseline_detail=detail)])
    ticket.update(qa_comparison=comparison,ticket_qa=dict(results=[dict(name=name,status="UNVERIFIED",detail=detail)]))
    state=dict(workspace_head="base",qa_candidate_planning=True,qa_previous=0,qa_bindings={name:ticket["task"]},
               qa_cases=[case],tickets=[ticket],log=[],qa_comparison=comparison)
    return state

class Migration(unittest.TestCase):
    def migrate(self,s):
        return farm_team.migrate_hidden_text(s,s["tickets"],s["qa_cases"])

    def test_migrate_only_observation_keep_assertions(self):
        s=snapshot()
        original=copy.deepcopy(s["qa_cases"][0])
        self.assertTrue(self.migrate(s))
        case=s["qa_cases"][0]
        self.assertEqual([x["action"] for x in case["steps"]],[x["action"] for x in original["steps"]])
        self.assertEqual([x.get("include_hidden") for x in case["steps"]],[None,True,None,True])
        self.assertEqual(s["qa_plan_changes"][0]["before"],original)
        self.assertNotIn("qa_comparison",s["tickets"][0])
        self.assertFalse(self.migrate(s))

    def test_manual_retry_keeps_migrated_suite(self):
        import developer as d, workspace_checkpoint as cp
        s=snapshot()
        s.update(workspace="w",model="dev",commits=[])
        s["tickets"][0]["owner"]="dev"
        cp.stamp(s,"base",125,5,"test")
        brief=d.Brief(name="test",prompt="Idle state",model="dev",workspace="w",workspace_head="base",repairs=10)
        resumed=cp.fork(s,brief,"old","retry")
        self.assertTrue(resumed["qa_cases"][0]["steps"][1]["include_hidden"])
        self.assertEqual(resumed["workspace_checkpoint"]["seconds"],0)
        self.assertEqual(farm_team.restore_checks(resumed,resumed["tickets"]),resumed["qa_cases"])
        self.assertNotIn("include_hidden",s["qa_cases"][0]["steps"][1])

    def test_protected_and_unrelated_evidence(self):
        for mutation in (
            lambda s:s.update(qa_previous=1),
            lambda s:s["tickets"][0].update(status="done"),
            lambda s:s["tickets"][0].update(operator_qa=True),
            lambda s:s["tickets"][0].update(check="Wait 2 seconds, visible status remains unchanged"),
            lambda s:s["qa_comparison"]["checks"][0].update(before="PASS"),
            lambda s:s["tickets"][0]["ticket_qa"]["results"][0].update(detail="Different error"),
            lambda s:s.update(workspace_head="changed"),
            lambda s:s["qa_comparison"].update(suite="old suite"),
        ):
            s=snapshot()
            mutation(s)
            before=copy.deepcopy(s)
            self.assertFalse(self.migrate(s))
            self.assertEqual(s,before)
