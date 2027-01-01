import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import qa_scope
import review_guard
import ticket_qa as tq


def progress(*args):
    pass


cfg=NS(autonomy=True,qa_model="qa",model_copy=lambda **kw:cfg)
case=dict(name="[T1] Price",steps=[dict(action="text",selector="#price",value="50")])
ticket=dict(task="Purchase",check="Price becomes 50")


def mapping(*numbers):
    return json.dumps(dict(matches=[dict(case=i,ticket=1,evidence="direct",reason="price") for i in numbers]))


class Recovery(unittest.TestCase):
    def test_isolate_bad_ids(self):
        generate=Mock(side_effect=[mapping(1,1),mapping(0),mapping(8)])
        with patch.dict("sys.modules",developer=NS(generate=generate)):
            rows=qa_scope.evaluate(cfg,[ticket],[case,case],progress)
        self.assertEqual([x.case for x in rows],[1,2])
        self.assertEqual([len(x.args[2]["cases"]) for x in generate.call_args_list],[2,1,1])

    def test_tag_is_never_proof(self):
        generate=Mock(return_value=mapping())
        state=dict(log=[],qa_previous=1)
        saved=dict(case,name="Saved")
        suite=[saved,case]
        with patch.dict("sys.modules",developer=NS(generate=generate)):
            qa_scope.preflight(cfg,state,[dict(ticket)],suite,progress)
            self.assertEqual(state["qa_coverage"][0]["status"],"partial")
            self.assertIs(suite[0],saved)
            with self.assertRaises(tq.Blocked):
                qa_scope.evaluate(cfg,[ticket],[dict(case,name="New")],progress)

    def test_isolate_audit_preserves_negative(self):
        positive=review_guard.Audit(checks=[dict(proven=True,reason="value")])
        negative=review_guard.Audit(checks=[dict(proven=False,reason="missing")])
        with patch.object(review_guard,"ask",side_effect=[positive,negative,positive]) as ask:
            report=review_guard.coverage(cfg,"",dict(cases=[case,case]),[])
        self.assertEqual([x.proven for x in report.checks],[False,True])
        self.assertEqual(ask.call_count,3)

    def test_budget_and_checkpoint_required(self):
        state=dict(log=[])
        t=dict(ticket,qa_plan_attempted=True)
        err=tq.InvalidDraft("invalid case")
        self.assertFalse(tq.schedule_recheck(cfg,state,t,err,1))
        state["workspace_checkpoint"]=dict(candidate=dict(checksum="pending"))
        self.assertFalse(tq.schedule_recheck(cfg,state,t,err,0))
        self.assertTrue(tq.schedule_recheck(cfg,state,t,err,1))
        self.assertNotIn("qa_plan_attempted",t)
        self.assertFalse(tq.schedule_recheck(cfg,state,t,err,1))

    def test_missing_result_does_not_hide_failure(self):
        with self.assertRaises(tq.Blocked) as exc:
            tq.classify(cfg,dict(log=[]),ticket,[case,case],
                        dict(qa_results=[dict(status="FAIL")]),progress,False)
        self.assertNotIsInstance(exc.exception,tq.RetryQA)

    def test_worker_rechecks_identical_candidate(self):
        from tests.legacy import test_automatic_qa as fixture
        from tests.legacy import test_workspace_build as wb
        from tests.legacy import test_manager as tm
        self.client=None
        wb.Builds.setUp(self)
        self.brief.update(automatic_qa=True,lock_html=False,autonomy=True,repairs=1)
        self.start=lambda:wb.Builds.start(self)
        # Staged discovery is separate from acceptance. Preserve the actual
        # missing-result recovery and repeat the same candidate, not an edit.
        with patch.object(tm.developer,"check",side_effect=[fixture.PASS,dict(issues=[]),fixture.PASS]):
            result=wb.Builds.job(self,[wb.EMPTY,wb.edit(("index.html","",fixture.HTML)),
                                      fixture.PLAN,fixture.SCOPE])["result"]
        self.assertTrue(result["passed"],result["log"])
        self.assertEqual(result["tickets"][0]["tries"],1)
        self.assertEqual(len(result["commits"]),1)
        self.assertIn("observe",result["tickets"][0]["qa_recovery"])

    def test_malformed_repair_preserves_candidate_for_alternative_plan(self):
        from tests.legacy import test_workspace_build as wb
        from tests.legacy import test_manager as tm
        import foreman_control as fc
        wb.Builds.setUp(self)
        self.start=lambda:wb.Builds.start(self)
        self.brief.update(manager="boss",reviewer="review",autonomy=True,repairs=2)
        strategies=[]
        reviewed=[]
        def answer(b,instruction,data,plan):
            if plan=="assign":
                return tm.plan(tm.ticket("Build counter"))
            if plan=="ws_read":
                return wb.read("x.py") if reviewed else wb.EMPTY
            if plan=="ws_edit":
                return wb.edit(("x.py","","x=1"))
            if plan=="review":
                current=data["candidate"]["files"]["x.py"]
                reviewed.append(current)
                return tm.review("amount incorrect") if current=="x=1" else tm.review()
            if plan=="assess":
                return tm.decision("accept")
            if plan=="arbitrate":
                key=("edit_" if not strategies else "rework_")+fc.fingerprint("dev")[:12]
                self.assertIn(key,data["choices"])
                strategies.append(key)
                return tm.output(dict(target=key,reason="Revise retained source"))
            if plan=="ws_lines":
                self.assertIn("x=1",str(data["snippets"]))
                self.assertFalse((self.root/"x.py").exists())
                if len(strategies)==1:
                    return "{}"  # malformed edit schema, must not overwrite checkpoint
                self.assertIn("Rework",data["repair_approach"])
                return wb.replace("x.py","x=2")
            self.fail("Unexpected model stage: "+str(plan))
        result=wb.Builds.job(self,answer)["result"]
        self.assertTrue(result["passed"],result["log"])
        self.assertEqual(len(strategies),2)
        self.assertIn("previous candidate retained",str(result["log"]))
        self.assertEqual(len(result["commits"]),1)
        self.assertEqual(reviewed,["x=1","x=2"])
        self.assertEqual((self.root/"x.py").read_text(),"x=2")
