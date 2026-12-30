import base64
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
import ticket_qa as q

def case(name, *steps):
    return dict(name=name,steps=[dict(action=a,selector=s,**({"value":v} if v else {})) for a,s,v in steps])

def blob(s):
    return dict(data=base64.b64encode(s.encode()).decode())

B={"x.html":blob('<div hidden><button id="restart">Restart</button></div>'),
   "c.js":blob('const config={startLives:20}')}
click=("click","#restart","")
show=("visible","#restart","")
live=("text","#status","Lives: 20")
good=case("[T2] Restart",show,click,live)
config=NS(prompt="test",qa_model="qa",game=False,evidence_review=False,model_copy=lambda **k:None)

class TicketTests(unittest.TestCase):
    def setUp(self):
        self.ctx=q.context(B,"x.html")
        self.state=dict(log=[],qa_previous=0)
        self.tickets=[dict(task="Defeat",check="over"),dict(task="Restart",check="reset")]
        self.suite=[case("[T1] Lost",show),good]
        q.bind(self.state,self.suite,self.tickets)

    def test_select(self):
        self.assertEqual(q.select(self.state,self.suite,self.tickets[1]),[good])
        self.assertEqual(len(self.state["qa_cases"]),2)
    def test_prior(self):
        self.state["qa_previous"]=1
        self.assertFalse(q.select(self.state,self.suite,self.tickets[0]))
    def test_fallback(self):
        self.assertEqual(q.owner(case("Defeat and restart",show),self.tickets),1)
    def test_hidden(self):
        self.assertIn("hidden",q.problem(case("Restart",click,live),self.ctx))
        self.assertFalse(q.problem(good,self.ctx))
    def test_value(self):
        self.assertIn("startLives",q.problem(case("Reset",show,click,("text","#status","Lives: 10")),self.ctx))
    def test_pixels(self):
        self.assertTrue(q.problem(case("Bigger enemy",("changed_canvas","#game","")),self.ctx))
    def test_victory(self):
        self.assertTrue(q.problem(case("Victory",click,("text","#status","Victory!")),self.ctx))
    def test_missing(self):
        with self.assertRaises(q.Blocked):
            q.classify(config,self.state,self.tickets[1],[good],{},print,False)
        self.assertEqual(self.state["qa_owner"],"QA")
    def test_regression(self):
        with self.assertRaises(q.Blocked):
            q.classify(config,self.state,self.tickets[1],self.suite,
                       dict(qa_results=[dict(status="FAIL"),dict(status="PASS")]),print,True)
    def test_dispute(self):
        for proven in (True,False):
            guard=NS(coverage=lambda *a:NS(checks=[NS(proven=proven,reason="reason")]))
            with patch.dict("sys.modules",review_guard=guard):
                def run():
                    q.classify(config,self.state,self.tickets[1],[good],
                               dict(qa_results=[dict(status="FAIL")]),lambda *a:None,False)
                if proven:
                    run()
                    self.assertEqual(self.state["qa_owner"],"Developer")
                else:
                    with self.assertRaises(q.Blocked):run()
    def test_stage(self):
        with patch.object(q.auto,"run_browser",return_value=dict(issues=[],qa_results=[dict(status="PASS")])) as run:
            _,errors=q.stage(config,self.state,self.tickets[1],[good],B,"x.html",print)
            self.assertEqual(run.call_args.args[3],[good])
            self.assertFalse(errors)
            self.assertNotIn("qa_results",self.state)
    def test_replan(self):
        import json
        self.suite[1]=case("[T2] Restart",click,live)
        with patch.dict("sys.modules",developer=NS(generate=lambda *a:json.dumps(dict(cases=[good])))):
            result=q.prepare(config,self.state,self.tickets[1],2,self.suite,B,"x.html",lambda *a:None)
        self.assertEqual(result,[good])
        self.assertEqual(self.state["qa_cases"][1],good)

    def css_retry(self, second):
        import json
        invalid = case("[T2] Restart", show, ("click", "button:has-text('Restart')", ""), live)
        self.suite[1] = case("[T2] Restart", click, live)
        calls = []
        def generate(cfg, msg, data, mode):
            calls.append(mode)
            if len(calls) == 2:
                self.assertEqual(data["invalid_selectors"], ["cases[0].steps[1]"])
            self.assertLessEqual(len(calls), 2)
            return json.dumps(dict(cases=[invalid if len(calls) == 1 else second]))
        with patch.dict("sys.modules", developer=NS(generate=generate)):
            return q.prepare(config,self.state,self.tickets[1],2,self.suite,B,"x.html",lambda *a:None)

    def test_correct_selector_only(self):
        fixed = case("[T2] Restart", show, click, ("visible", "#status", ""))
        self.assertEqual(self.css_retry(fixed), [good])
        self.assertIn("correcting unsupported CSS", str(self.state["log"]))

    def test_css_retry_still_invalid(self):
        with self.assertRaises(q.Blocked):
            self.css_retry(case("[T2] Restart", show, ("click", "button:first-child", ""), live))
        self.assertEqual(self.state["qa_owner"], "QA")
        self.assertNotIn("input_value", str(self.state["log"]))

    def test_css_retry_cannot_skip_click(self):
        with self.assertRaises(q.Blocked):
            self.css_retry(case("[T2] Restart", show, live))
