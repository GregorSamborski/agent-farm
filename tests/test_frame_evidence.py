import base64
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
import ticket_qa as tq
import visual_qa as visual


def progress(*args):
    pass


class FrameEvidence(unittest.TestCase):
    def setUp(self):
        self.b=NS(game=False,qa_model="",visual_qa=True,automatic_qa=True,evidence_review=True)
        self.t=dict(task="Style",check="Distinct styles",requires_frames=True)
        self.case=dict(name="Style comparison",steps=[dict(action="click",selector="#game"),
                                                     dict(action="drawn",selector="#game")])
        self.bundle={"page.html":dict(data=base64.b64encode(b'<canvas id="game"></canvas>').decode())}
        self.s=dict(log=[],tickets=[self.t],qa_bindings={self.case["name"]:self.t["task"]})
        self.cases=visual.route_canvas(self.b,self.s,self.t,[self.case],[self.case])
        self.result=dict(name=self.t["check"],status="PASS",frames=[1,2],evidence="Different styles")
        self.s["qa_results"]=[dict(name=self.case["name"],status="PASS")]

    def stage(self,status):
        def inspect(b,s,t,*args):
            s["visual_results"]=[dict(self.result,status=status)]
            if status!="UNVERIFIED":s["qa_skipped"]=[]
            return ["FAIL Visual QA"] if status=="FAIL" else []
        report=dict(issues=[],qa_results=[dict(status="PASS")])
        with patch.object(tq.auto,"run_browser",return_value=report),patch.object(visual,"inspect",side_effect=inspect),patch("review_guard.audit",side_effect=AssertionError("premature audit")):
            return tq.stage(self.b,self.s,self.t,self.cases,self.bundle,"page.html",progress)[1]

    def test_ticket_pass(self):
        self.assertEqual(self.stage("PASS"),[])
        self.assertIn("appearance verified",str(self.s["log"]))
        self.assertTrue(self.s["qa_skipped"])

    def test_failure_goes_to_repair(self):
        self.assertEqual(self.stage("FAIL"),["FAIL Visual QA"])

    def test_unverified_blocks(self):
        with self.assertRaises(tq.Blocked):self.stage("UNVERIFIED")

    def test_stale_ticket_is_not_final_proof(self):
        self.t["visual_results"]=[self.result]
        with self.assertRaises(tq.Blocked):visual.audit_after_frames(self.b,self.s,progress)

    def test_wrong_goal_or_missing_frame(self):
        for result in (dict(self.result,name="different"),dict(self.result,frames=[1,1])):
            self.s["visual_results"]=[result]
            with self.assertRaises(tq.Blocked):visual.audit_after_frames(self.b,self.s,progress)

    def test_saved_and_independent_cases_still_audited(self):
        self.s["visual_results"]=[self.result]
        saved=dict(self.case,name="Saved")
        other=dict(name="Value",steps=[dict(action="text",selector="#score",value="3")])
        self.s.update(qa_previous=1,qa_cases=[saved,self.case,other],
                      qa_results=[dict(name=x["name"],status="PASS") for x in (saved,self.case,other)])
        with patch("review_guard.audit",return_value=["weak"]) as audit:
            self.assertEqual(visual.audit_after_frames(self.b,self.s,progress),["weak"])
            self.assertEqual(audit.call_args.args[1]["qa_cases"],[saved,other])
        self.assertEqual(len(self.s["qa_cases"]),3)
