"""Role evidence, selection and bounded management rotation (offline)."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch,Mock
import json
import farm_stats as stats
import foreman_control as fc
import qa_lab
import evolution
import base64

class Config(NS):
    def model_copy(self,update):
        return Config(**dict(vars(self),**update))

class Roles(unittest.TestCase):
    def state(self):
        row=dict(id="test",revision="revision",author="qa",status="VERIFIED_FAIL",
                 protected=True,baseline=[1],candidate=[2],approval=dict(reviewer="review"),
                 reviewer="audit")
        case=dict(status="VERIFIED_FAIL",module_queue=dict(key="case",tests=[row]))
        t=dict(task="task",check="check",status="active",module_suite=dict(cases=[case]),
                foreman_decisions=[dict(action="triage",manager="chief",scope="scope",incident="incident",
                                       outcome="product_failure")])
        return dict(workspace="w",tickets=[t],log=[]),row

    def test_quality_dedup_neutral_and_correct_failed_product(self):
        state,row=self.state()
        first=stats.snapshot(state)
        same=stats.snapshot(state)
        board=stats.role_board([("a",1,first),("b",2,same)])
        by={(x["model"],x["role"]):x for x in board}
        self.assertEqual(by["qa","qa_model"]["useful"],1)
        self.assertEqual(by["chief","manager"]["score"],66.67)
        self.assertEqual(by["audit","reviewer"]["useful"],1)
        row["status"]="DISPUTED"
        after=stats.snapshot(state)
        board=stats.role_board([("a",1,first),("b",2,after)])
        qa=next(x for x in board if x["model"]=="qa")
        self.assertIsNone(qa["score"])
        self.assertEqual(qa["unresolved"],1)

    def test_format_does_not_count_transport_as_bad_quality(self):
        state={}
        evolution.collect(state,"qa","qa_program",1,10,True)
        evolution.collect(state,"qa","qa_program",1,0,False,replied=False)
        board=stats.role_board([],state)
        self.assertEqual(board[0]["calls"],1)
        self.assertIsNone(board[0]["score"])
        self.assertEqual(board[0]["format_score"],66.67)

    def test_recommendation_prioritizes_role_history_and_independence(self):
        state,_=self.state()
        records=[("a",1,stats.snapshot(state))]
        team,warnings=stats.recommend_team(["dev","chief","qa","review","audit","remote"],
                                         ["dev","chief","qa","review","audit"],records)
        self.assertEqual(team["model"],"dev")
        self.assertEqual(team["qa_model"],"qa")
        self.assertNotIn(team["reviewer"],("dev","qa","remote"))
        self.assertEqual(team["manager"],"chief")
        self.assertNotEqual(team["manager_backup"],team["manager"])
        self.assertNotIn(team["manager_backup"],("dev","remote"))

    def test_rotation_uses_actual_fallback_manager_and_existing_budget(self):
        b=Config(autonomy=True,delegation=True,manager="remote",manager_backup="other",
                 model="dev",reviewer="review",qa_model="qa",workspace="w",rescue_pool="team",
                 zero_budget=False)
        t=dict(task="task",check="check",status="active",foreman_decisions=[
            dict(action="draft_"+str(i),scope="old",incident=str(i),manager="fallback",
                 outcome="unverified",reason="No progress") for i in range(3)])
        s=dict(log=[],tickets=[t],workspace_head="head",
               workspace_checkpoint=dict(candidate=dict(body=dict(actor="dev",diff="fp"))))
        g=Mock(return_value=json.dumps(dict(target="triage",reason="Classify the focused issue")))
        with patch.dict("sys.modules",developer=NS(generate=g)),patch("delegation.available",side_effect=lambda b,s,m:[x for x in m if x]):
            row=fc.choose(b,s,t,"scope",{"failure":"observed"},{"triage":"Classify"},Mock(),5,"dev")
            self.assertEqual(row["manager"],"other")
            self.assertEqual(fc.acting_model(b,s,t),"other")
            self.assertEqual(s["foreman_switches"][-1]["primary"],"fallback")
            self.assertEqual(len(t["foreman_decisions"]),4)
            self.assertEqual(fc.rotate(b,s,t,"other","dev",t["foreman_decisions"]),"other")
        self.assertEqual(len(t["foreman_rotations"]),1)

    def test_numbered_lines_resolve_only_actual_contiguous_source(self):
        code="export const first = 1;\nexport const second = 2;\n"
        packet=dict(modules={"src.mjs":code})
        bundle={"src.mjs":{"data":base64.b64encode(code.encode()).decode()}}
        numbered=qa_lab.numbered_source(packet)
        self.assertIn("2: export const second",numbered["modules"]["src.mjs"])
        claim=qa_lab.RecoveryDiagnosis(decision="source_gap",reason="Literal code contradicts requirement",
                                        path="src.mjs",line_start=2,line_end=2)
        self.assertTrue(qa_lab.resolve_source_claim(claim,packet,bundle))
        self.assertEqual(claim.quote,"export const second = 2;")
        bogus=claim.model_copy(update={"line_start":5,"line_end":5,"quote":""})
        self.assertFalse(qa_lab.resolve_source_claim(bogus,packet,bundle))
        clipped=dict(modules={"src.mjs":"export const first = 1;\n[... source omitted ...]\nexport const second = 2;"})
        both=claim.model_copy(update={"line_start":1,"line_end":3,"quote":""})
        self.assertFalse(qa_lab.resolve_source_claim(both,clipped,bundle))
