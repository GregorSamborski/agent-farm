"""Regression for repeated recovery on identical browser evidence."""
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import foreman_control as fc
import farm_team
import qa_css
import ticket_qa as tq
import automatic_qa as auto


class Config(NS):
    def model_copy(self, update):
        return Config(**dict(vars(self), **update))


def scenario(name):
    return dict(name=name,steps=[dict(action="css",selector=".hero",
        operator="starts_with",value="background-image=starts_with linear-gradient")])


def browser_result(case,actual="linear-gradient(135deg, red, blue)",ms=10):
    return dict(name=case["name"],status="FAIL",failure_kind="assertion",
                detail="Time "+str(ms),trace=[dict(step=1,action="css",selector=".hero",
                status="FAIL",operator="starts_with",property="background-image",
                expected="starts_with linear-gradient",observed=actual,ms=ms)],elapsed_ms=ms)


class Outcomes(unittest.TestCase):
    def setUp(self):
        self.b=Config(autonomy=True,delegation=True,manager="chief",manager_backup="",
                      model="dev",qa_model="qa",reviewer="review",workspace="project",
                      prompt="Modern gradient design",zero_budget=False)
        self.case=scenario("[T1] gradient")
        self.t=dict(task="Modern gradient design",check="Show gradients",status="active",
                    ticket_qa=dict(results=[browser_result(self.case)]))
        self.state=dict(log=[],tickets=[self.t],qa_cases=[self.case],qa_bindings={self.case["name"]:self.t["task"]},
                        workspace_checkpoint=dict(candidate=dict(body=dict(diff="fp",actor="dev"))))
        self.generate=Mock()
        mod=patch.dict("sys.modules",developer=NS(generate=self.generate))
        mod.start();self.addCleanup(mod.stop)
        avail=patch.object(fc.delegation,"available",side_effect=lambda b,s,models:list(filter(None,models)))
        avail.start();self.addCleanup(avail.stop)

    def test_actual_evidence_not_diagnosis_or_timing(self):
        original=fc.browser_failure(self.t,self.case,[],"DisputedTest","Diagnosis A")
        self.t["ticket_qa"]["results"]=[browser_result(self.case,ms=200)]
        same=fc.browser_failure(self.t,self.case,[],"DisputedTest","Diagnosis B")
        self.assertEqual(original,same)
        altered=copy.deepcopy(self.case)
        altered["steps"].append(dict(action="visible",selector="footer"))
        self.assertEqual(original,fc.browser_failure(self.t,altered,[],"DisputedTest","Unrelated step changed"))
        self.t["ticket_qa"]["results"]=[browser_result(self.case,actual="none")]
        changed=fc.browser_failure(self.t,self.case,[],"DisputedTest","Diagnosis C")
        self.assertNotEqual(original,changed)

    def test_same_failure_selects_different_strategy_and_records_outcome(self):
        self.generate.side_effect=[json.dumps(dict(target="replan",reason="First plan")),
                                   json.dumps(dict(target="delegate_plan_reviewer",reason="Independent test"))]
        with patch.object(farm_team,"journal") as memory:
            run=lambda reason:fc.qa_recover(self.b,self.state,self.t,1,
                tq.DisputedTest(self.case,reason),lambda *a:None,5,"",[])
            self.assertTrue(run("Invalid assertion first description"))
            self.t["ticket_qa"]["results"]=[browser_result(self.case,ms=500)]
            self.assertTrue(run("Same invalid assertion described differently"))
            self.assertNotIn("replan",self.generate.call_args.args[2]["choices"])
            self.assertEqual(self.t["foreman_decisions"][0]["outcome"],"ineffective")
            self.assertEqual(self.t["qa_strategy"]["action"],"delegate_plan")
            self.assertEqual(memory.call_args.kwargs["metadata"]["strategy"],"replan")

    def test_transport_migrates_only_current_failed_case(self):
        old=scenario("Saved")
        passed=scenario("[T1] previously passing")
        self.state.update(qa_cases=[old,passed,self.case],qa_previous=1)
        self.state["qa_bindings"][passed["name"]]=self.t["task"]
        self.t["qa_comparison"]=dict(checks=[dict(name=passed["name"],before="PASS")])
        self.assertTrue(tq.repair_transport(self.b,self.state,self.t,self.state["qa_cases"]))
        self.assertEqual(self.state["qa_cases"][:2],[old,passed])
        corrected=self.state["qa_cases"][-1]
        self.assertEqual(corrected["steps"][0]["value"],"background-image=linear-gradient")
        self.assertEqual(corrected["steps"][0]["operator"],"starts_with")
        self.assertTrue(qa_css.compare_style("linear-gradient(135deg, red, blue)","linear-gradient","starts_with"))
        self.assertFalse(qa_css.compare_style("none","linear-gradient","starts_with"))
        self.assertEqual(self.state["qa_plan_changes"][-1]["before"],self.case)
        self.assertFalse(tq.repair_transport(self.b,self.state,self.t,self.state["qa_cases"]))

    def test_literal_and_operator_qa_preserved(self):
        for value,op in [("--custom=starts_with example","starts_with"),
                         ("content=starts_with example","starts_with"),
                         ("background-image=starts_with example","equals")]:
            x=dict(action="css",selector="body",value=value,operator=op)
            self.assertEqual(qa_css.canonical_generated_step(x),x)
        self.t["operator_qa"]="Use exactly the supplied test"
        self.assertFalse(tq.repair_transport(self.b,self.state,self.t,self.state["qa_cases"]))

    def test_memory_persists_outcome_and_retrieves_for_related_local_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def folder(parent,name):
                p=parent/name;p.mkdir(exist_ok=True,parents=True);return p
            fake=NS(root=lambda:root,folder=folder,identifier=lambda x:x,
                    read=lambda p,n:p.read_text() if p.exists() else "",
                    write=lambda p,s:p.write_text(s))
            with patch.dict("sys.modules",farm_memory=fake):
                row=dict(action="replan",reason="Change CSS",incident="stable",manager="chief")
                fc.settle(self.b,self.state,self.t,row,"ineffective","Same browser assertion failed again")
                path=root/"projects/workspace-project/recovery-outcomes-v1.json"
                data=json.loads(path.read_text())
                self.assertEqual(data[0]["recovery"]["outcome"],"ineffective")
                self.assertIn("Same browser assertion",data[0]["recovery"]["cause"])
                new_state=dict(log=[])
                result=farm_team.recall(self.b,new_state,{"task":"Modern gradient design"},"arbitrate")
                self.assertIn("ineffective",result["team_history"][0])
                # Same outcome is not written twice.
                fc.settle(self.b,self.state,self.t,row,"ineffective","Duplicate")
                self.assertEqual(len(json.loads(path.read_text())),1)

    def test_persisted_identical_failure_changes_next_recovery_choices(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ",{"AGENT_FARM_MEMORY_DIR":tmp}):
            self.state["workspace_head"]="accepted"
            options={"replan":"new test","delegate":"independent author"}
            evidence={"machine_failure":{"error":"actual assertion"}}
            choose=lambda t,state,opts=options:fc.choose(self.b,state,t,"qa:fp:0",evidence,opts,lambda *a:None,5,"dev")
            self.generate.return_value=json.dumps(dict(target="replan",reason="Try original strategy"))
            row=choose(self.t,self.state)
            fc.settle(self.b,self.state,self.t,row,"ineffective","Identical measured failure")
            t=dict(task=self.t["task"],check=self.t["check"])
            fresh=dict(log=[],workspace_head="accepted",workspace_checkpoint=self.state["workspace_checkpoint"])
            self.generate.return_value=json.dumps(dict(target="delegate",reason="Use independent author"))
            self.assertEqual(choose(t,fresh)["action"],"delegate")
            packet=self.generate.call_args.args[2]
            self.assertNotIn("replan",packet["choices"])
            self.assertEqual(packet["compatible_recovery_history"][0]["outcome"],"ineffective")
            # Different contract, target capability or candidate may try again.
            self.generate.return_value=json.dumps(dict(target="replan",reason="Use corrected approach"))
            for changed,state,opts in (
                (dict(task=t["task"],check="Different contract"),fresh,options),
                (dict(task=t["task"],check=t["check"]),fresh,dict(options,replan="new corrected test")),
                (dict(task=t["task"],check=t["check"]),dict(fresh,workspace_checkpoint=dict(candidate=dict(body=dict(diff="changed")))),options)):
                self.assertEqual(choose(changed,state,opts)["action"],"replan")

    def test_unverified_transport_and_success_are_not_blacklisted(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ",{"AGENT_FARM_MEMORY_DIR":tmp}):
            for outcome in ("unverified","verified"):
                t=dict(task=self.t["task"],check=self.t["check"]+outcome)
                state=dict(log=[],workspace_head="head",workspace_checkpoint=self.state["workspace_checkpoint"])
                choose=lambda ticket:fc.choose(self.b,state,ticket,"qa:fp:0",{"failure":"same"},{"replan":"test"},lambda *a:None,5,"dev")
                self.generate.return_value=json.dumps(dict(target="replan",reason="Concrete test"))
                row=choose(t)
                fc.settle(self.b,state,t,row,outcome,"Recorded outcome")
                self.assertIsNotNone(choose(dict(task=t["task"],check=t["check"])))
                self.assertIn("replan",self.generate.call_args.args[2]["choices"])

    def test_acceptance_marks_only_pending_strategy(self):
        self.t["foreman_decisions"]=[dict(action="replan",outcome="ineffective"),
                                    dict(action="delegate_plan",reason="new model",incident="new")]
        with patch.object(farm_team,"journal"):
            fc.accepted(self.b,self.state,self.t)
        self.assertEqual(self.t["foreman_decisions"][0]["outcome"],"ineffective")
        self.assertEqual(self.t["foreman_decisions"][1]["outcome"],"accepted")


if __name__=="__main__":
    unittest.main()
