import unittest
from types import SimpleNamespace
import ticket_qa as q
from qa_baseline import fingerprint


class MixedQA(unittest.TestCase):
    def setUp(self):
        self.b=SimpleNamespace(autonomy=True)
        self.cases=[dict(name="Saved header",steps=[dict(action="css",selector="h1",value="color=red")]),
                    dict(name="Workflow",steps=[dict(action="checked",selector="div.card")])]
        self.state=dict(log=[],workspace_head="head",qa_previous=1,qa_cases=self.cases,
                        qa_bindings={"Workflow":"Edit JS"})
        self.t=dict(task="Edit JS",reproductions=[dict(name="Saved header",confirmed=True,first="color",second="color")],
                    qa_comparison=dict(head="head",suite=fingerprint(self.cases),checks=[
                        dict(name="Saved header",transition="FAIL_TO_FAIL",baseline_detail="color"),
                        dict(name="Workflow",before="UNVERIFIED")]))
        self.report=dict(qa_transitions=["FAIL_TO_FAIL","UNVERIFIED"],qa_results=[
            dict(status="FAIL",detail="color"),dict(status="UNVERIFIED",detail="Not a checkbox or radio button")])

    def classify(self):
        q.classify(self.b,self.state,self.t,self.cases,self.report,lambda *a:None,True)

    def test_only_new_case_replanned(self):
        with self.assertRaises(q.BrowserTestError):self.classify()
        self.assertEqual(list(self.t["invalid_browser"]),["Workflow"])
        self.assertEqual(self.report["qa_results"][0]["status"],"FAIL")

    def test_saved_failure_remains_blocking(self):
        self.report["qa_results"][1]=dict(status="PASS")
        self.report["qa_transitions"][1]="PASS_TO_PASS"
        errors=q.auto.results(self.state,self.report)
        self.classify()
        self.assertEqual(self.state["qa_owner"],"Developer")
        self.assertEqual(errors,["FAIL Saved header: color"])

    def test_unconfirmed_or_stale_requires_review(self):
        for key in ("head","suite"):
            with self.subTest(key=key):
                self.setUp()
                self.t["qa_comparison"][key]="stale"
                with self.assertRaises(q.Blocked) as caught:self.classify()
                self.assertNotIsInstance(caught.exception,q.RetryQA)

    def test_new_regression_never_reclassified(self):
        self.t["qa_comparison"]["checks"][0]["transition"]="PASS_TO_FAIL"
        with self.assertRaises(q.Blocked) as caught:self.classify()
        self.assertNotIsInstance(caught.exception,q.RetryQA)
