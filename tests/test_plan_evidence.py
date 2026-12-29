import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import qa_scope
import review_guard as guard
import ticket_qa


def progress(*args):
    pass


cfg=NS(prompt="Change the counter",qa_model="qa",model_copy=lambda **kw:cfg)
case=dict(name="counter",steps=[dict(action="click",selector="#add"),
                                dict(action="visible",selector="#status")])
ticket=dict(task="Increment",check="Read the new counter value")


class PlanEvidence(unittest.TestCase):
    def test_order(self):
        from developer import ordered_tickets
        a=NS(task="Add",check="value",directive="store",owner="alternate")
        b=NS(task="Render",check="color",directive="draw",owner="primary")
        self.assertEqual(ordered_tickets([b,a],["Add","Render"]),[a,b])
        for bad in ([a,a],[b],[a,NS(task="Other")]):
            with self.assertRaises(ValueError):
                ordered_tickets(bad,["Add","Render"])

    def test_scope(self):
        match=dict(case=1,ticket=1,evidence="direct",reason="claimed")
        valid=json.dumps(dict(matches=[match]))
        generate=Mock(side_effect=['{"matches":[]}',valid,valid])
        with patch.dict("sys.modules",developer=NS(generate=generate)):
            state=dict(log=[])
            t=dict(ticket)
            qa_scope.preflight(cfg,state,[t],[case],progress)
            self.assertEqual(t["qa_gap"],"partial")
            t["check"]="Status becomes visible"
            self.assertEqual(qa_scope.evaluate(cfg,[t],[case],progress)[0].evidence,"direct")

    def test_duplicate_mapping(self):
        row=dict(case=1,ticket=1,evidence="direct",reason="claimed")
        generate=Mock(return_value=json.dumps(dict(matches=[row,row])))
        with patch.dict("sys.modules",developer=NS(generate=generate)):
            with self.assertRaises(ticket_qa.Blocked):
                qa_scope.evaluate(cfg,[ticket],[case,case],progress)
        self.assertEqual(generate.call_count,2)

    def test_bound_audit(self):
        state=dict(tickets=[ticket],qa_bindings={"counter":"Increment"},log=[],
                   qa_cases=[case],qa_results=[dict(name="counter",status="PASS")])
        negative=guard.Audit(checks=[dict(proven=False,reason="Missing value")])
        with patch.object(guard,"ask",side_effect=[guard.Audit(checks=[]),negative]) as ask:
            self.assertTrue(guard.audit(cfg,state,progress))
        self.assertEqual(ask.call_count,2)
        self.assertEqual(ask.call_args.args[-1]["cases"][0]["acceptance"],ticket["check"])
        self.assertNotIn("acceptance",case)
        self.assertEqual(state["qa_results"][0]["status"],"UNVERIFIED")

    def test_negative_is_final(self):
        negative=guard.Audit(checks=[dict(proven=False,reason="No evidence")])
        with patch.object(guard,"ask",return_value=negative) as ask:
            self.assertIs(guard.coverage(cfg,"",dict(failures=[case]),[]),negative)
        ask.assert_called_once()

    def test_bad_json_then_bad_count(self):
        generate=Mock(side_effect=["{",'{"checks":[]}'])
        with patch.dict("sys.modules",developer=NS(generate=generate)):
            with self.assertRaisesRegex(InterruptedError,"expected 1 checks"):
                guard.coverage(cfg,"",dict(cases=[case]),[])
        self.assertEqual(generate.call_count,2)
