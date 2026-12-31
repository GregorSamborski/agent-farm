import unittest
import ticket_qa as qa
import qa_baseline


class MissingImplementation(unittest.TestCase):
    def setUp(self):
        self.case=dict(name="Switch tabs",steps=[dict(action="visible",selector=".selected")])
        self.suite=[self.case]
        self.row=dict(name="Switch tabs",after="FAIL",transition="FAIL_TO_FAIL",failure_kind="assertion")
        self.comparison=dict(head="rev",suite=qa_baseline.fingerprint(self.suite),
            checks=[dict(name="Title",after="PASS",transition="FAIL_TO_PASS"),self.row])
        self.ticket=dict(task="Change actions in main.js",check="main.js works",
            reproductions=[dict(name="Switch tabs",confirmed=True,first="missing")],
            qa_comparison=self.comparison)
        self.state=dict(workspace_head="rev",log=[],qa_bindings={"Switch tabs":self.ticket["task"]},
            manual_history=[dict(mode="resume",previous_reason="Switch tabs: disputed")])

    def route(self,path="theme.css"):
        return qa.missing_implementation(self.state,self.ticket,qa.DisputedTest(self.case,"disputed"),
            {path:"code"},[dict(path="main.js")],"css diff")

    def test_resume_and_retry_limit(self):
        with self.assertRaises(qa.DisputedTest):
            qa.resume_dispute(self.state,self.ticket,self.suite,self.comparison)
        self.assertEqual(self.route()["target"],"main.js")
        self.assertEqual(self.route()["gains"],["Title"])
        self.ticket["source_retry_head"]="rev"
        self.assertIsNone(self.route())

    def test_scope(self):
        self.assertIsNone(self.route("main.js"))
        self.row["failure_kind"]="interaction"
        self.assertIsNone(self.route())
        self.row["failure_kind"]="assertion"
        self.ticket["reproductions"][0]["confirmed"]=False
        self.assertIsNone(self.route())
        self.ticket["reproductions"][0]["confirmed"]=True
        self.ticket["check"]="optional"
        self.assertIsNone(self.route())
