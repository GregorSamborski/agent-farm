import unittest
import ticket_qa
import qa_baseline


class Pending(unittest.TestCase):
    def setUp(self):
        self.cases=[dict(name=name,steps=[dict(action="click",selector="#a"),
            dict(action="visible",selector="#a.on",**coords)])
            for name,coords in [("A",{}),("B",dict(x=0,y=0))]]
        self.state=dict(workspace_head="abc",qa_bindings=dict(A="edit ui.js",B="edit ui.js"))
        self.ticket=dict(task="edit ui.js",check="ui.js works",reproductions=[
            dict(name=n,confirmed=True,first="missing") for n in "AB"])
        self.report=dict(head="abc",suite=qa_baseline.fingerprint(self.cases),checks=[
            dict(name=n,after="FAIL",transition="FAIL_TO_FAIL",failure_kind="assertion") for n in "AB"])

    def target(self):
        return ticket_qa.pending_script(self.state,self.ticket,self.cases,self.report,
            ["ui.js","other.js"],{"style.css":"x"})

    def test_duplicates(self):
        self.assertEqual(self.target(),"ui.js")
        self.ticket["script_retry_head"]="abc"
        self.assertIsNone(self.target())

    def test_different_failure(self):
        self.ticket["reproductions"][0]["first"]="other"
        self.assertIsNone(self.target())

    def test_regression(self):
        self.report["checks"][0]["transition"]="PASS_TO_FAIL"
        self.assertIsNone(self.target())

    def test_saved(self):
        self.state["qa_previous"]=1
        self.assertIsNone(self.target())
