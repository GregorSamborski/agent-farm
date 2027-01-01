"""Old generated CSS text drafts must not permanently block Resume."""
import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import farm_team
import qa_pipeline
import ticket_qa
from tests.test_candidate_grounded_qa import bundle, check


class CheckpointMigration(unittest.TestCase):
    def setUp(self):
        self.saved=check("Saved check","#status")
        self.done=check("[T1] Start exists","#start-game")
        self.old=dict(name="[T2] Idle state",steps=[
            dict(action="wait",value="2000"),
            dict(action="css",selector="#status",value="textContent=Ready")])
        self.t=dict(task="Idle state",check="Status remains unchanged while waiting",
                    status="active",kind="IMPLEMENT",qa_candidate_plan="old",
                    qa_strategy=dict(case=self.old["name"],action="delegate_plan"),
                    qa_recovery=dict(replan="old syntax"),
                    qa_plan_attempted=True,invalid_browser={self.old["name"]:"old syntax"},
                    rejected_expectations=["ready","not proven safe to release"],
                    qa_rejected_scenarios=[dict(kind="coverage",case=dict(name=self.old["name"],
                        steps=[dict(action="text",selector="#status",value="Ready")]))],
                    ticket_qa=dict(results=[dict(name=self.old["name"],status="UNVERIFIED")]))
        self.tickets=[dict(task="Start menu",status="done"),self.t]
        self.s=dict(log=[],qa_candidate_planning=True,qa_previous=1,
                    qa_cases=[self.saved,self.done,self.old],
                    qa_bindings={self.done["name"]:"Start menu",self.old["name"]:"Idle state"},
                    qa_coverage=[dict(ticket=1,status="direct",cases=[dict(name=self.done["name"])]),
                                 dict(ticket=2,status="direct",cases=[dict(name=self.old["name"])])],
                    qa_skipped=[],workspace_checkpoint=dict(candidate=dict(body=dict(diff="old"))))

    def restore(self):
        return farm_team.restore_checks(self.s,self.tickets)

    def test_quarantine_and_replan_against_staged_candidate(self):
        original=copy.deepcopy(self.old)
        suite=self.restore()
        self.assertEqual(suite,[self.saved,self.done])
        self.assertEqual(self.s["qa_previous"],1)
        self.assertEqual(self.s["qa_coverage"][0]["status"],"direct")
        self.assertEqual(self.s["qa_coverage"][1]["status"],"missing")
        self.assertNotIn("qa_candidate_plan",self.t)
        self.assertNotIn("qa_strategy",self.t)
        self.assertNotIn("qa_plan_attempted",self.t)
        self.assertEqual(self.t["rejected_expectations"],["not proven safe to release"])
        self.assertEqual(self.t["qa_schema_migrations"][0]["cases"][0]["case"],original)
        self.restore()
        self.assertEqual(len(self.t["qa_schema_migrations"]),1)
        b=SimpleNamespace(workspace="w",autonomy=True,qa_model="qa",manager="pm",
                          model="dev",prompt="Idle state",game=True)
        b.model_copy=lambda **kw:b
        fresh=dict(name="Idle observed",steps=[
            dict(action="wait",value="2000"),
            dict(action="unchanged_text",selector="#status")])
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_plan":
                self.assertEqual(packet["existing"],[self.saved,self.done])
                self.assertEqual(packet["context"]["acceptance"][0]["check"],self.t["check"])
                return json.dumps(dict(cases=[fresh]))
            return json.dumps(dict(matches=[dict(case=1,ticket=1,evidence="direct",
                reason="Observes the unchanged status",observation="presence")]))
        with patch("developer.generate",side_effect=generate),patch("automatic_qa.run_browser",
                return_value=dict(issues=[],qa_results=[dict(status="PASS")],
                                  observed=[dict(tag="p",id="status")])):
            qa_pipeline.stage_plan(b,self.s,self.t,2,suite,bundle(),"index.html",{},Mock())
        self.assertEqual(suite[:2],[self.saved,self.done])
        self.assertEqual(ticket_qa.select(self.s,suite,self.t)[0]["steps"],fresh["steps"])
        self.assertEqual(self.s["qa_coverage"][1]["status"],"direct")
        self.assertEqual(self.t["qa_candidate_plan"],"old")

    def test_protected_and_ambiguous_checks_block_without_removal(self):
        for kind in ("saved","done","operator","passed","failed","baseline","unbound","duplicate","other_error"):
            with self.subTest(kind=kind):
                self.setUp()
                if kind=="saved":self.s["qa_previous"]=3
                if kind=="done":self.t["status"]="done"
                if kind=="operator":self.t["operator_qa"]="Keep this exact test"
                if kind in ("passed","failed"):
                    self.t["ticket_qa"]["results"][0]["status"]="PASS" if kind=="passed" else "FAIL"
                if kind=="baseline":self.t["qa_comparison"]=dict(checks=[dict(name=self.old["name"],before="PASS")])
                if kind=="unbound":self.s["qa_bindings"].pop(self.old["name"])
                if kind=="duplicate":self.s["qa_cases"].append(copy.deepcopy(self.old))
                if kind=="other_error":self.s["qa_cases"].append(dict(name="Broken",steps=[]))
                original=copy.deepcopy(self.s["qa_cases"])
                with self.assertRaises(ticket_qa.Blocked):self.restore()
                self.assertEqual(self.s["qa_cases"],original)
                self.assertNotIn("qa_schema_migrations",self.t)

    def test_peer_and_other_dispute_remain(self):
        peer=check("[T2] Other goal","#status")
        self.s["qa_cases"].append(peer)
        self.s["qa_bindings"][peer["name"]]=self.t["task"]
        self.s["qa_coverage"][1]["cases"].append(dict(name=peer["name"]))
        self.t["invalid_browser"][peer["name"]]="other issue"
        self.t["qa_rejected_scenarios"].append(dict(kind="assertion",case=dict(name=peer["name"],
            steps=[dict(action="text",selector="#status",value="Ready")])))
        self.restore()
        self.assertIn(peer,self.s["qa_cases"])
        self.assertEqual(self.t["qa_gap"],"partial")
        self.assertEqual(self.t["rejected_expectations"],["ready","not proven safe to release"])
        self.assertEqual(self.t["invalid_browser"],{peer["name"]:"other issue"})
