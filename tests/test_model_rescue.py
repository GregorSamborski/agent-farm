import sys,unittest
from types import SimpleNamespace
from unittest.mock import patch,Mock
import httpx
import farm_team,repair_session,model_rescue as mr
import foreman_control as fc

class Config(SimpleNamespace):
    def model_copy(self,update):
        return Config(**{**vars(self),**update})

class Rescue(unittest.TestCase):
    def setUp(self):
        self.b=Config(workspace="w",autonomy=True,rescue_pool="local",model="dev",zero_budget=False,
                      manager="chief",manager_backup="",alternate="",third="",reviewer="",qa_model="",
                      diagnostician="",prompt="Site",context_tokens=16384)
        self.s=dict(log=[],workspace_head="abc",workspace_checkpoint=dict(candidate=dict(body=dict(actor="dev",diff="fp"))))
        self.local=["dev","extra","other","last","fifth","hidden:cloud"]
        self.enterContext(patch.dict(sys.modules,cockpit=SimpleNamespace(installed_models=lambda:self.local)))
        self.enterContext(patch.object(mr.ext,"enforced",return_value=False))
        self.enterContext(patch.object(mr.ext,"models",side_effect=lambda zero:[] if zero else ["gemini-api::extra"]))

    def test_outsider(self):
        t=dict(task="Change app",check="works",status="active",kind="FIX",owner="dev")
        action="edit_"+fc.fingerprint("extra")[:12]
        with patch.object(fc,"choose",return_value=dict(action=action,reason="Read handlers",incident="xyz")) as chooser:
            plan=repair_session.intent(self.b,self.s,t,"dev",["dev"],"failed","product",Mock(),3,"diff",[],{})
        self.assertIn(action,chooser.call_args.args[5])
        self.assertEqual(plan["model"],"extra")
        self.assertEqual(repair_session.pending(self.s,t),plan)

    def test_scope(self):
        self.assertEqual(mr.catalog(self.b,self.s),self.local[:-1])
        self.b.rescue_pool="all"
        self.assertIn("gemini-api::extra",mr.catalog(self.b,self.s))
        self.b.zero_budget=True
        self.assertNotIn("gemini-api::extra",mr.catalog(self.b,self.s))
        self.b.autonomy=False
        self.assertFalse(mr.catalog(self.b,self.s))

    def run_call(self,cb,stage="ws_read"):
        return farm_team.dispatch(self.b,self.s,"",{},stage,cb)

    def test_limit(self):
        cb=Mock(side_effect=httpx.ReadTimeout("timeout"))
        with self.assertRaises(httpx.ReadTimeout):self.run_call(cb)
        self.assertEqual([x.args[0].model for x in cb.call_args_list],self.local[:4])

    def test_author_and_verdict(self):
        self.b.model="critic"
        cb=Mock(side_effect=[ValueError("Empty model response"),"reject"])
        self.assertEqual(self.run_call(cb,"review"),"reject")
        self.assertEqual([x.args[0].model for x in cb.call_args_list],["critic","extra"])
        self.assertIn("critic",self.s["rate_limit_until"])

    def test_vision(self):
        self.b.rescue_pool="all"
        cb=Mock(side_effect=[mr.VisualCapacity("full"),"ok"])
        with patch("visual_qa.supports_vision",side_effect=lambda m:m=="other"):
            self.assertEqual(self.run_call(cb,"visual_review"),"ok")
        self.assertEqual(cb.call_args.args[0].model,"other")

    def test_no_retry(self):
        cb=Mock(side_effect=ValueError("Budget exhausted"))
        with self.assertRaises(ValueError):self.run_call(cb)
        self.assertEqual(cb.call_count,1)

    def test_transport_quarantine_shared_across_roles(self):
        import delegation
        self.b.rescue_pool="team"
        cb=Mock(side_effect=httpx.ReadTimeout("Ollama stream deadline exceeded"))
        with self.assertRaises(httpx.ReadTimeout):self.run_call(cb,"qa_program")
        self.assertNotIn("dev",delegation.available(self.b,self.s,["dev","other"]))
        self.assertEqual(self.s["transport_unavailable"]["dev"]["stage"],"qa_program")
        other=Mock(return_value="ok")
        with self.assertRaises(delegation.ModelUnavailable):self.run_call(other,"review")
        other.assert_not_called()
        self.b.model="other"
        self.assertEqual(self.run_call(other,"review"),"ok")
        self.assertNotIn("other",self.s["transport_unavailable"])

    def test_local_qa_pool_expands_only_with_explicit_permission(self):
        import qa_lab
        self.b.delegation=True
        self.b.rescue_pool="all"
        self.b.qa_model="dev"
        self.s["transport_unavailable"]={"extra":{}}
        pool=qa_lab.local_pool(self.b,self.s)
        self.assertIn("other",pool)
        self.assertNotIn("extra",pool)
        self.assertNotIn("gemini-api::extra",pool)
        self.assertNotIn("hidden:cloud",pool)
        cfg=qa_lab.local_config(self.b,"other","reviewer")
        self.assertEqual(cfg.model,"other")
        self.assertEqual(cfg.rescue_pool,"team")
        self.b.rescue_pool="team"
        self.assertEqual(qa_lab.local_pool(self.b,self.s),["dev"])
        self.b.rescue_pool="all"
        self.b.delegation=False
        self.assertEqual(qa_lab.local_pool(self.b,self.s),["dev"])

    def test_external_fallback_does_not_receive_compatible_local_history(self):
        self.b.rescue_pool="all"
        self.b.model="chief"
        self.local=[]
        cb=Mock(side_effect=[httpx.ReadTimeout("timeout"),"ok"])
        data=dict(task="Site",compatible_recovery_history=[dict(outcome="verified")],compatible_history_rule="local")
        self.assertEqual(farm_team.dispatch(self.b,self.s,"",data,"arbitrate",cb),"ok")
        self.assertEqual(cb.call_args.args[0].model,"gemini-api::extra")
        self.assertEqual(cb.call_args.args[2],{"task":"Site"})

    def test_outcomes(self):
        for status,label,passed,reason,notes in [
            ("done","DONE",True,"",[]),("done","DONE_WITH_WARNINGS",True,"",["optional"]),
            ("paused","READY_FOR_REVIEW",False,"Final review needs operator review",[]),
            ("paused","BLOCKED",False,"Product failure",[]),("paused","PAUSED",False,"Pause requested",[]),
            ("failed","FAILED",False,"",[])]:
            s=dict(self.s,passed=passed,pause_reason=reason,review_notes=notes,workspace_final={"decision":"unsure"})
            result=mr.finish(dict(status=status,result=s))
            self.assertEqual(result["status"],status)
            self.assertEqual(s["build_outcome"],label)
            self.assertEqual(s["passed"],passed)
