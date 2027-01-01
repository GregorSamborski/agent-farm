"""Offline recovery control, explicit delegation only, no acceptance capability."""
import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import foreman_control as fc
import farm_team
import ticket_qa as tq


class Config(SimpleNamespace):
    def model_copy(self, update):
        return Config(**dict(vars(self), **update))


class ForemanTests(unittest.TestCase):
    def setUp(self):
        self.b = Config(autonomy=True, delegation=True, manager="chief",
                        manager_backup="", model="dev", alternate="dev2",
                        reviewer="review", qa_model="qa", zero_budget=False)
        self.t = dict(task="Page", check="Gradient and responsive navigation", status="active")
        self.state = dict(log=[], tickets=[self.t], qa_cases=[], qa_bindings={},
                          workspace_checkpoint=dict(candidate=dict(body=dict(diff="fp", actor="dev"))))
        self.generator = Mock()
        self.modules = patch.dict("sys.modules", developer=SimpleNamespace(generate=self.generator))
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.avail = patch.object(fc.delegation, "available", side_effect=lambda b,s,models: list(filter(None,models)))
        self.avail.start()
        self.addCleanup(self.avail.stop)

    def answer(self, *targets):
        self.generator.side_effect = [json.dumps(dict(target=t,reason="Use a different concrete experiment")) for t in targets]

    def choose(self, evidence, options=None, repairs=5):
        return fc.choose(self.b,self.state,self.t,"qa:fp:0",evidence,
                         options or {"replan":"new test"},lambda *a:None,repairs,"dev")

    def test_repeat_allowed_only_on_changed_evidence(self):
        self.answer("replan","replan")
        self.assertEqual(self.choose({"failure":"selector A"})["action"],"replan")
        self.assertIsNone(self.choose({"failure":"selector A"}))
        self.assertEqual(self.choose({"failure":"selector B"})["action"],"replan")
        self.assertEqual(self.generator.call_count,2)

    def test_invalid_action_cannot_approve(self):
        self.answer("accept","skip")
        self.assertIsNone(self.choose({"failure":"not observed"}))
        self.assertEqual(self.t["foreman_decisions"],[])
        self.assertEqual(self.generator.call_count,2)

    def test_budget_and_no_foreman(self):
        self.assertIsNone(self.choose({"failure":"x"},repairs=0))
        self.b.manager=""
        self.assertIsNone(self.choose({"failure":"x"}))
        self.generator.assert_not_called()

    def test_scope_budget(self):
        self.answer(*(["replan"]*fc.MAX_DECISIONS))
        for i in range(fc.MAX_DECISIONS):
            self.assertIsNotNone(self.choose({"failure":str(i)}))
        self.assertIsNone(self.choose({"failure":"new evidence"}))
        self.assertEqual(self.generator.call_count,fc.MAX_DECISIONS)

    def test_explicit_handover(self):
        self.b.manager_backup="backup"
        self.answer("replan","handover","replan")
        self.choose({"failure":"first"})
        result=self.choose({"failure":"new"})
        self.assertEqual(result["manager"],"backup")
        self.assertEqual(fc.acting_model(self.b,self.state),"backup")
        self.assertEqual([x.args[0].model for x in self.generator.call_args_list],["chief","chief","backup"])
        self.assertEqual(self.b.manager,"chief")
        self.assertEqual(self.state["foreman_switches"][0]["backup"],"backup")
        run=Mock(return_value="result")
        cfg=self.b.model_copy({"model":"chief"})
        self.assertEqual(farm_team.dispatch(cfg,self.state,"ask",{},"assess",run),"result")
        self.assertEqual(run.call_args.args[0].model,"backup")
        self.t["status"]="done"
        self.assertEqual(fc.acting_model(self.b,self.state),"chief")

    def test_handover_not_implicit_or_to_author(self):
        for backup in ("","dev"):
            self.b.manager_backup=backup
            self.answer("handover","handover")
            self.assertIsNone(self.choose({"failure":backup}))
            self.assertNotIn("acting_foreman",self.t)

    def test_product_switch_only_configured_developer(self):
        key="developer_"+fc.fingerprint("dev2")[:12]
        self.answer(key)
        result=fc.product_recover(self.b,self.state,self.t,"head","dev",["dev","dev2"],"bad edit",lambda *a:None,3)
        self.assertEqual(result[0],"dev2")
        self.assertEqual(self.t["foreman_decisions"][0]["action"],key)

    def test_invalid_delegated_draft_offers_different_planner(self):
        self.t["qa_strategy"]=dict(action="delegate_plan",model="dev2",slot="alternate",candidate="fp")
        self.t["qa_rejected_draft"]=dict(cases=[],reasons=["Missing assertion"])
        def choose(b,state,t,scope,evidence,options,*args,**kwargs):
            self.assertNotIn("delegate_plan_alternate",options)
            self.assertIn("delegate_plan_model",options)
            self.assertIn("replan",options)
            return dict(action="replan",reason="Use a different planner",manager="chief",incident="new")
        with patch.object(fc,"choose",side_effect=choose), patch("model_rescue.developers",return_value=["dev2"]):
            self.assertTrue(fc.qa_recover(self.b,self.state,self.t,1,tq.InvalidDraft("Bad draft"),
                                          lambda *a:None,3,"",[]))

    def test_qa_replan_does_not_replace_saved_scenario_or_candidate(self):
        current=dict(name="[T1] Current",steps=[dict(action="css",selector=".hero",value="color=red")])
        old=dict(name="Saved",steps=[dict(action="visible",selector="body")])
        self.state.update(qa_previous=1,qa_cases=[old,current],qa_bindings={current["name"]:self.t["task"]})
        before=copy.deepcopy(self.state["workspace_checkpoint"])
        self.answer("replan")
        self.assertTrue(fc.qa_recover(self.b,self.state,self.t,1,tq.DisputedTest(current,"unsupported expected value"),lambda *a:None,3,"",[]))
        self.assertEqual(self.state["workspace_checkpoint"],before)
        self.assertEqual(self.state["qa_cases"],[old,current])
        self.assertEqual(self.t["qa_strategy"]["case"],current["name"])
        self.assertFalse(fc.qa_recover(self.b,self.state,self.t,1,tq.DisputedTest(old,"saved"),lambda *a:None,3,"",[]))
        self.assertNotIn(old["name"],self.t["invalid_browser"])

    def test_incomplete_plan_does_not_blacklist_status_text(self):
        case=dict(name="[T1] Idle",steps=[dict(action="text",selector="#status",value="Ready")])
        self.state.update(qa_previous=0,qa_cases=[case],qa_bindings={case["name"]:self.t["task"]})
        self.t["invalid_browser"]={case["name"]:"Missing canvas evidence"}
        self.answer("replan")
        self.assertTrue(fc.qa_recover(self.b,self.state,self.t,1,tq.InvalidDraft("Incomplete evidence"),lambda *a:None,3,"",[]))
        self.assertNotIn("ready",self.t.get("rejected_expectations",[]))

    def test_pause_keeps_checkpoint(self):
        self.answer("pause")
        with self.assertRaises(tq.Blocked):
            fc.qa_recover(self.b,self.state,self.t,1,tq.InvalidDraft("invalid draft"),lambda *a:None,3,"",[])
        self.assertIn("candidate",self.state["workspace_checkpoint"])
        self.assertEqual(self.state["qa_owner"],"QA")


if __name__ == "__main__":
    unittest.main()
