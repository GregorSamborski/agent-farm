"""Acceptance payload must not carry an unbounded copy of ticket runtime history."""
import copy
import json
from types import SimpleNamespace
import unittest

import farm_team


class AcceptanceContext(unittest.TestCase):
    def setUp(self):
        self.b=SimpleNamespace(prompt="Preserve working navigation and improve appearance")
        self.state=dict(log=[])
        self.ticket=dict(task="Style the page",check="Keep layout and update tokens",
                         directive=dict(requirements=["Keep navigation"]),kind="EDIT",
                         qa_methods=["browser","frames"],qa_joint_evidence=True,
                         visual_goal="Keep layout and update tokens",owner="dev",tries=1,
                         qa_decisions=[dict(evidence="history"*3000)],
                         qa_strategy=dict(source="old source"*3000),
                         foreman_decisions=[dict(reason="previous strategy"*2000)],
                         visual_results=[dict(status="PASS",evidence="duplicate"*2000)])
        self.view=dict(files={"style.css":"body { color: red; }"},omitted=["app.js"],
                       qa_results=[dict(name="browser",status="PASS",trace=[dict(observed="red")])],
                       visual=[dict(status="PASS",evidence="Observed layout",frames=[1,2])],
                       qa_comparison=dict(checks=[dict(after="PASS")]))
        self.diff="+body { color: red; }"

    def test_drop_history_not_current_evidence(self):
        original=copy.deepcopy(self.ticket)
        payload=farm_team.acceptance_payload(self.b,self.state,self.ticket,self.view,self.diff,
                                            "All current checks passed",[],"No defects","Check actual source")
        self.assertEqual(self.ticket,original)
        self.assertEqual(payload["ticket"]["directive"],self.ticket["directive"])
        self.assertEqual(payload["ticket"]["check"],self.ticket["check"])
        self.assertEqual(payload["candidate"],self.view)
        self.assertEqual(payload["candidate_diff"],self.diff)
        self.assertEqual(payload["original_brief"],self.b.prompt)
        for key in ("qa_decisions","qa_strategy","foreman_decisions","visual_results"):
            self.assertNotIn(key,payload["ticket"])
        self.assertLess(len(json.dumps(payload)),len(json.dumps(self.ticket))//10)
        self.assertTrue(payload["checks_passed"])

    def test_blockers_are_retained_verbatim(self):
        errors=["FAIL navigation","UNVERIFIED image layout"]
        payload=farm_team.acceptance_payload(self.b,self.state,self.ticket,self.view,self.diff,
                                            "Partial",errors,"Review found blockers","Check actual source")
        self.assertFalse(payload["checks_passed"])
        self.assertEqual(payload["blockers"],errors)
        self.assertEqual(payload["review_summary"],"Review found blockers")

if __name__=="__main__":
    unittest.main()
