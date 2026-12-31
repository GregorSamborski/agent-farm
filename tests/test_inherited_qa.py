import copy,unittest
from unittest.mock import patch
import inherited_qa as qa
import model_rescue

class Operator(unittest.TestCase):
    def setUp(self):
        cases=[dict(name=n,steps=[dict(action="rect",selector=".card",value="height>=20")]) for n in ("hero","menu","new")]
        self.rows=[dict(status="UNVERIFIED",failure_kind="test",detail="rect requires one match, found 3: .card",
                    trace=[dict(step=1,selector=".card",matched=3)]),dict(status="FAIL",detail="width"),dict(status="PASS",detail="ok")]
        self.s=dict(tickets=[dict(task="first",status="done"),dict(task="last",status="active")],
            workspace_head="base",workspace_checkpoint=dict(candidate=dict(checksum="abc")),
            qa_cases=cases,qa_bindings=dict(hero="first",menu="first",new="last"),log=[],
            worker_suite_ready=True,build_outcome="READY_FOR_REVIEW")
        self.prior=([qa.base.fingerprint(c) for c in cases],[qa.base.compact(row) for row in self.rows])
        self.report=dict(issues=[],qa_results=self.rows)
        self.compare()
        self.token=qa.approval(self.s)
        self.assertTrue(self.token)

    def compare(self):
        qa.base.Baseline("base",False,None,None).compare(self.s,self.s["tickets"][-1],self.s["qa_cases"],self.report,self.prior)
        qa.auto.results(self.s,self.report)

    def verify(self):
        qa.verify(self.s,self.token,self.report,self.prior)

    def test_confirm(self):
        self.verify()
        result=model_rescue.finish(dict(status="done",result=self.s))
        self.assertEqual(result["result"]["build_outcome"],"DONE_WITH_WARNINGS")
        self.assertEqual(self.s["qa_results"][1]["status"],"FAIL")

    def test_regression(self):
        self.rows[-1].update(status="FAIL",detail="new")
        self.compare()
        self.assertRaises(qa.tq.Blocked,self.verify)

    def test_candidate_changed(self):
        self.s["workspace_checkpoint"]["candidate"]["checksum"]="other"
        self.assertRaises(qa.tq.Blocked,self.verify)

    def test_test_changed(self):
        self.s["qa_cases"][0]["steps"][0]["value"]="height>=1"
        self.assertRaises(qa.tq.Blocked,self.verify)

    def test_runtime_issue(self):
        self.report["issues"]=["script error"]
        self.assertRaises(qa.tq.Blocked,self.verify)

    def test_incomplete(self):
        self.rows.pop()
        self.assertRaises(qa.tq.Blocked,self.verify)

    def test_changed_failure(self):
        self.rows[1]["detail"]="different"
        self.compare()
        self.assertRaises(qa.tq.Blocked,self.verify)

    def test_prior_ticket_only(self):
        self.s["qa_bindings"]["menu"]="last"
        self.assertIsNone(qa.approval(self.s))

    def test_probe(self):
        orig=copy.deepcopy(self.s["qa_cases"])
        with patch.object(qa.auto,"run_browser",return_value=dict(qa_results=[dict(status="PASS")])) as run:
            qa.probe(self.s,{},"index.html",False,None)
            self.assertEqual(len(run.call_args.args[3][0]["steps"]),3)
        self.assertEqual(self.s["qa_cases"],orig)
        self.assertEqual(self.s["qa_results"][0]["status"],"UNVERIFIED")
        self.assertNotIn("workspace_checkpoint",qa.compact(self.s))
