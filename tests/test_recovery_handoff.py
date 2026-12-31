import sys,unittest
from unittest.mock import Mock,patch
import ticket_qa as tq


class BrowserRoute(unittest.TestCase):
    def run_route(self,reason):
        case=dict(name="Switch tabs",steps=[dict(action="click",selector="#tab")])
        t=dict(task="tabs",check="switch",qa_strategy=dict(action="runtime",case=case["name"],candidate="abc"),
               invalid_browser={case["name"]:reason},qa_plan_attempted=True)
        s=dict(log=[],qa_bindings={case["name"]:"tabs"},workspace_checkpoint={"candidate":{"body":{"diff":"abc"}}})
        d=Mock()
        d.generate.return_value='{"method":"browser","reason":"DOM events","fields":[]}'
        b=Mock(autonomy=True,manager="local",qa_model="local",delegation=True)
        with patch.dict(sys.modules,developer=d,delegation=Mock()):
            for _ in range(2):
                self.assertEqual(tq.repair_probe(b,s,t,1,[case],{"a.js":{"data":"YQ=="}},[],["a.js"],Mock(),True),[])
        self.assertEqual(t["qa_strategy"]["action"],"replan")
        self.assertIn(case["name"],t["invalid_browser"])
        self.assertNotIn("qa_plan_attempted",t)
        self.assertNotIn("runtime_contract",t)
        return d.generate.call_count

    def test_new(self):
        self.assertEqual(self.run_route("invalid test"),1)

    def test_resume(self):
        self.assertEqual(self.run_route("QA · Probe inconclusive: Planner requested browser: DOM events"),0)
