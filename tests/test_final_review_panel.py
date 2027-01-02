"""Controlled model replies, real panel ledger, shared recovery and repair routing."""
from contextvars import ContextVar
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import httpx
import automatic_qa
import final_review_panel as panel
import foreman_control as fc
import repair_session
import recovery


class Config(SimpleNamespace):
    def model_copy(self, update):
        return Config(**dict(vars(self), **update))


def opinion(decision="pass", reason="Observed evidence supports the requested behavior", proposal=""):
    return json.dumps(dict(decision=decision,reason=reason,proposal=proposal))


class Panel(unittest.TestCase):
    def setUp(self):
        self.b=Config(workspace="work",autonomy=True,delegation=True,rescue_pool="all",
            final_review_panel=True,model="writer",manager="chief",reviewer="first",
            diagnostician="external:remote",qa_model="second",alternate="third",
            manager_backup="",architect="",third="",fallbacks={},zero_budget=False,
            prompt="Build site",adaptive=True,context_tokens=16384,
            thinking=Config(diagnostician="off"))
        self.t=dict(task="Finish site",check="Verify button",status="active",owner="writer")
        self.s=dict(workspace_head="abc",log=[],tickets=[self.t],
                    workspace_checkpoint=dict(candidate=dict(body=dict(actor="writer",diff="fp"))),
                    prior_role_board=[dict(model=m,role="reviewer",score=n)
                                      for m,n in (("bad",99),("first",90),("second",80),("third",70),("spare",60))])
        self.data=dict(brief=self.b.prompt,files={"index.html":"<button>Go</button>"},
                       checks=[{"name":"Button"}],results=[dict(name="Button",status="PASS",elapsed_ms=1)])
        self.actor_modes={"bad":["off","on"],"first":["off","on"],"second":["low","high"],
                          "third":["medium"],"spare":["on"],"writer":["on"],"external:remote":["on"]}
        self.d=SimpleNamespace(unsupported_think=ContextVar("unsupported",default=set()),
            thinking_modes=lambda m:self.actor_modes.get(m,[]),generate=Mock())
        patches=[patch.dict("sys.modules",developer=self.d),
                 patch("model_rescue.catalog",return_value=["spare","bad","external:remote","no-thinking","writer"])]
        for p in patches:p.start();self.addCleanup(p.stop)

    def call(self,progress=None):
        return panel.run(self.b,self.s,self.t,self.data,"Review real evidence",progress or Mock())

    def models(self):
        return [r.args[0].model for r in self.d.generate.call_args_list]

    def test_three_distinct_even_after_two_votes_and_transport_handoff(self):
        self.d.generate.side_effect=[httpx.ReadTimeout("stream timeout"), opinion(),opinion(),opinion("repair",
            "A distinct focus path is not covered","Check keyboard focus and add a focused browser test")]
        progress=Mock()
        self.assertEqual(self.call(progress).decision,"pass")
        self.assertEqual(self.models(),["bad","first","second","third"])
        p=self.t["final_review_panels"][0]
        self.assertEqual(p["counts"],{"pass":2,"repair":1,"unsure":0})
        self.assertEqual(len(p["votes"]),3)
        self.assertIn("bad",self.s["transport_unavailable"])
        for call in self.d.generate.call_args_list:
            cfg,_,data,stage=call.args
            self.assertEqual(stage,"qa_final_panel")
            self.assertEqual(cfg.rescue_pool,"team")
            self.assertFalse(cfg.adaptive)
            self.assertIn(cfg.thinking.diagnostician,("on","high","medium","low"))
            self.assertEqual(data,self.data)
            self.assertNotIn("votes",data)
        self.assertEqual(p["votes"][1]["thinking"],"high")
        self.assertTrue(any("recorded 3/3" in a.args[0] for a in progress.call_args_list))

    def test_invalid_is_replaced_but_unsure_is_not(self):
        self.d.generate.side_effect=["{}",opinion("unsure","Evidence does not cover the click","Measure the click outcome"),
            opinion(),opinion("repair","Wrong selector in click handler","Fix handler and rerun click check")]
        self.assertEqual(self.call().decision,"unsure")
        p=self.t["final_review_panels"][-1]
        self.assertEqual(p["status"],"split")
        self.assertEqual(self.models(),["bad","first","second","third"])
        self.assertEqual(p["failures"][0]["model"],"bad")
        self.assertEqual(len(p["votes"]),3)

    def test_resume_preserves_opinions_and_changed_source_requires_new_panel(self):
        self.d.generate.return_value=opinion()
        def checkpoint(label,*args):
            if "recorded 1/3" in label:raise InterruptedError("operator pause")
        with self.assertRaises(InterruptedError):self.call(checkpoint)
        self.assertEqual(len(self.t["final_review_panels"][0]["votes"]),1)
        self.s=json.loads(json.dumps(self.s));self.t=self.s["tickets"][0]
        self.data["results"][0]["elapsed_ms"]=22
        self.assertEqual(self.call().decision,"pass")
        self.assertEqual(self.models(),["bad","first","second"])
        self.assertEqual(self.call().decision,"pass")
        self.assertEqual(len(self.models()),3)
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="new"
        self.assertEqual(self.call().decision,"pass")
        self.assertEqual(len(self.models()),6)
        self.assertEqual(len(self.t["final_review_panels"]),2)
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="fp"
        self.assertEqual(self.call().decision,"pass")
        self.assertEqual(len(self.models()),6)
        self.assertEqual(self.t["active_final_panel"],self.t["final_review_panels"][0]["id"])
        from inherited_qa import compact
        self.assertEqual(compact(self.s)["tickets"][0]["final_review_panels"][0]["id"],self.t["active_final_panel"])

    def test_insufficient_even_if_two_matching(self):
        self.b.rescue_pool="team"
        self.actor_modes={"first":["on"],"second":["low"]}
        self.d.generate.return_value=opinion()
        self.assertEqual(self.call().decision,"unsure")
        self.assertEqual(len(self.models()),2)
        self.assertEqual(self.t["final_review_panels"][0]["status"],"incomplete")
        self.actor_modes["third"]=["on"]
        self.assertEqual(self.call().decision,"pass")
        self.assertEqual(self.models(),["first","second","third"])

    def test_failed_or_missing_evidence_overrides_pass_majority(self):
        self.d.generate.return_value=opinion()
        self.data["results"][0]["status"]="FAIL"
        self.assertEqual(self.call().decision,"unsure")
        self.assertEqual(self.t["final_review_panels"][0]["status"],"evidence_blocked")
        self.data["results"]=[]
        self.assertEqual(self.call().decision,"unsure")
        self.assertEqual(len(self.t["final_review_panels"]),2)

    def test_consensus_repair_passes_proposals_to_foreman(self):
        self.d.generate.side_effect=[opinion("repair","The handler is missing a reset operation","Restore the reset in the handler and measure it"),
            opinion(),opinion("repair","The state remains stale after the button click","Reset the state and rerun the accepted scenario")]
        self.assertEqual(self.call().decision,"repair")
        self.assertEqual(self.s["workspace_final"]["counts"]["repair"],2)
        old=deepcopy(self.s["workspace_checkpoint"])
        action="edit_"+fc.fingerprint("writer")[:12]
        with patch.object(fc,"choose",return_value=dict(action=action,reason="Use panel findings",incident="xyz")) as chooser:
            plan=repair_session.intent(self.b,self.s,self.t,"writer",["writer"],
                self.s["workspace_final"]["reason"],"final_panel_repair",Mock(),3,"diff",[],{})
        packet=chooser.call_args.args[4]
        self.assertEqual(len(packet["final"]["proposals"]),2)
        self.assertIn("majority",packet["instruction"])
        self.assertEqual(plan["evidence"]["final"]["counts"]["repair"],2)
        self.assertEqual(self.s["workspace_checkpoint"],old)

    def test_final_workspace_entry_uses_panel_and_legacy_unchanged(self):
        self.d.generate.return_value=opinion()
        self.s.update(qa_cases=self.data["checks"],qa_results=self.data["results"])
        with tempfile.TemporaryDirectory() as root:
            view={"files":self.data["files"]}
            verdict=automatic_qa.final(self.b,self.s,Path(root),view,Mock(),ticket=self.t)
            self.assertEqual(verdict.decision,"pass")
            self.assertEqual(len(self.models()),3)
            self.b.final_review_panel=False
            self.assertEqual(automatic_qa.final(self.b,self.s,Path(root),view,Mock(),ticket=self.t).decision,"pass")
            self.assertEqual(self.d.generate.call_args.args[-1],"qa_final")

    def test_panel_transport_controller_does_not_retry_same_identity(self):
        import inference_profile
        self.d.call_state=ContextVar("state",default=dict(log=[]))
        b=self.b.model_copy(update={"model":"first","minutes":60})
        args=dict(model="first",options={"num_ctx":16384},messages=[])
        response=httpx.Response(500,request=httpx.Request("POST","http://ollama:11434/api/chat"))
        with patch.object(inference_profile,"configure",return_value=("id",8192,0)),patch.object(recovery,"tracked_post",return_value=response) as post:
            self.assertIs(recovery.request(b,args,60,stage="qa_final_panel"),response)
            post.assert_called_once()
        with patch.object(inference_profile,"configure",return_value=("id",8192,0)),patch.object(recovery,"tracked_post",side_effect=httpx.ReadTimeout("timeout")) as post:
            with self.assertRaises(httpx.ReadTimeout):recovery.request(b,args,60,stage="qa_final_panel")
            post.assert_called_once()

    def test_unavailable_thinking_control_is_replaced(self):
        self.d.generate.side_effect=[ValueError("Model rejected thinking control; final panel requires thinking"),
                                    opinion(),opinion(),opinion()]
        self.assertEqual(self.call().decision,"pass")
        self.assertEqual(self.models(),["bad","first","second","third"])
        self.assertEqual(self.t["final_review_panels"][0]["failures"][0]["model"],"bad")

    def test_operator_time_limit_is_not_a_failed_vote(self):
        self.d.generate.side_effect=TimeoutError("Time budget exhausted")
        with self.assertRaises(TimeoutError):self.call()
        self.assertEqual(self.t["final_review_panels"][0]["votes"],[])
        self.assertEqual(self.t["final_review_panels"][0]["failures"],[])
