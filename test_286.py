from unittest import TestCase
from unittest.mock import patch,Mock
from types import SimpleNamespace
import tempfile
from pathlib import Path
import automatic_qa as auto
import qa_baseline as qb
import ticket_qa as tq


def scenario(name="Tower"):
    return dict(name=name,steps=[dict(action="visible",selector="#game")])


def report(*results):
    return dict(issues=[],qa_results=[dict(status=s,detail="observation") for s in results])


class Comparison(TestCase):
    def setUp(self):
        self.b=SimpleNamespace(game=False,qa_model="qa",workspace="w",evidence_review=False)
        self.snapshot=Mock(return_value=("index.html",{"old":1}))
        self.base=qb.Baseline("abc",False,self.snapshot,Mock())
        self.case=scenario()
        self.cases=[self.case]
        self.state=dict(log=[],qa_cases=self.cases,qa_bindings={},qa_previous=1)
        self.ticket=dict(task="tower")

    def test_matrix(self):
        for a,b,expected in [("PASS","PASS","PASS_TO_PASS"),("FAIL","PASS","FAIL_TO_PASS"),
                             ("PASS","FAIL","PASS_TO_FAIL"),("FAIL","FAIL","FAIL_TO_FAIL"),
                             ("UNVERIFIED","FAIL","UNVERIFIED"),("PASS","UNVERIFIED","UNVERIFIED")]:
            self.assertEqual(qb.transition(*report(a,b)["qa_results"]),expected)
        self.assertEqual(qb.transition(dict(status="FAIL",detail="a"),dict(status="FAIL",detail="b")),"CHANGED_FAILURE")

    def test_cache_and_repair(self):
        with patch.object(auto,"run_browser",side_effect=[report("FAIL"),report("PASS")]) as run:
            prior=self.base.prepare(self.cases)
            self.base.prepare(self.cases)
            self.assertEqual(run.call_count,1)
            self.case["steps"][0]["timeout_ms"]=2000
            candidate=report("PASS")
            self.base.compare(self.state,self.ticket,self.cases,candidate,prior)
            self.assertEqual(run.call_count,2)
            self.assertEqual(candidate["qa_transitions"],["PASS_TO_PASS"])
            self.snapshot.assert_called_once()

    def test_missing_entry(self):
        self.snapshot.return_value=(None,{})
        with patch.object(auto,"run_browser") as run:
            self.assertEqual(self.base.before(self.cases)[0]["status"],"UNVERIFIED")
            run.assert_not_called()

    def test_unknown_not_cached(self):
        with patch.object(auto,"run_browser",side_effect=[report(),report("PASS")]):
            self.assertEqual(self.base.before(self.cases)[0]["status"],"UNVERIFIED")
            self.assertEqual(self.base.before(self.cases)[0]["status"],"PASS")

    def test_prior_failure_not_charged(self):
        r=report("FAIL")
        with patch.object(auto,"run_browser",return_value=report("FAIL")):
            self.base.compare(self.state,self.ticket,self.cases,r,self.base.prepare(self.cases))
        with self.assertRaisesRegex(tq.Blocked,"FAIL_TO_FAIL"):
            tq.classify(self.b,self.state,self.ticket,self.cases,r,Mock(),True)
        self.assertEqual(self.state["qa_owner"],"QA")

    def test_regression(self):
        r=report("FAIL")
        with patch.object(auto,"run_browser",return_value=report("PASS")):
            self.base.compare(self.state,self.ticket,self.cases,r,self.base.prepare(self.cases))
        tq.classify(self.b,self.state,self.ticket,self.cases,r,Mock(),True)
        self.assertEqual(self.state["qa_owner"],"Developer")
        self.assertEqual(len(auto.results(self.state,r)),1)

    def test_stage_and_report(self):
        import base64
        bundle={"index.html":dict(data=base64.b64encode(b'<canvas id="game"></canvas>').decode())}
        with patch.object(auto,"run_browser",side_effect=[report("FAIL"),report("PASS")]) as run:
            r,errors=tq.stage(self.b,self.state,self.ticket,self.cases,bundle,"index.html",Mock(),self.base)
            self.assertEqual(run.call_args_list[0].args[0],{"old":1})
            self.assertFalse(errors)
            self.assertEqual(r["qa_transitions"],["FAIL_TO_PASS"])
            auto.results(self.state,r)
            with tempfile.TemporaryDirectory() as tmp:
                auto.save(Path(tmp),self.state)
                self.assertIn("FAIL_TO_PASS",(Path(tmp)/auto.REPORT).read_text())

    def test_flaky_candidate(self):
        import base64
        bundle={"index.html":dict(data=base64.b64encode(b'<canvas id="game"></canvas>').decode())}
        with patch.object(auto,"run_browser",side_effect=[report("PASS"),report("FAIL"),report("PASS")]):
            with self.assertRaises(tq.Blocked):
                tq.stage(self.b,self.state,self.ticket,self.cases,bundle,"index.html",Mock(),self.base)
            self.assertEqual(self.state["qa_comparison"]["checks"][0]["transition"],"UNVERIFIED")
