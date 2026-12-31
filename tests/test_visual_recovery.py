import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import visual_qa as v

bad = json.dumps(dict(steps=[dict(action="click",selector="button")]))
good = json.dumps(dict(steps=[dict(action="click",selector="button",label="Blue")]))
frames = [dict(image="first"),dict(image="second")]
captured = dict(qa_results=[dict(status="CAPTURED",frames=frames)])


class VisualRecovery(unittest.TestCase):
    def run_check(self, plans, reports, verdict="PASS"):
        self.state = dict(log=[],qa_blueprint=dict(visible=[dict(tag="button")]*2))
        cfg = NS(visual_qa=True,automatic_qa=True,prompt="Compare colors",model_copy=lambda **k:None)
        self.ticket = dict(task="Color",visual_goal="Compare colors")
        review = json.dumps(dict(findings=[dict(target=0,status=verdict,frames=[1,2],observation="appearance",covers_target=True,evidence="Blue after click")]))
        self.d = NS(generate=Mock(side_effect=plans+[review]),check=Mock(side_effect=reports))
        with patch.dict("sys.modules",developer=self.d),patch.object(v,"choose",return_value=("model","vision")):
            return v.inspect_ticket(cfg,self.state,self.ticket,{"page":dict(data="")}, "page",
                                    dict(image="initial"),lambda *a:None)

    def test_invalid_selector(self):
        self.assertEqual(self.run_check([bad,good],[captured]),[])
        packet=self.d.generate.call_args_list[1].args[2]
        self.assertIn("Ambiguous",packet["rejection"])
        self.assertEqual(packet["_images"],["initial"])
        self.assertEqual(self.ticket["visual_results"][0]["status"],"PASS")
        self.d.check.assert_called_once()

    def test_repeat_invalid(self):
        from ticket_qa import Blocked
        with self.assertRaisesRegex(Blocked,"Ambiguous|Manual verification required"):
            self.run_check([bad,bad],[])
        self.d.check.assert_not_called()
        self.assertEqual(self.d.generate.call_count,2)

    def test_static_capture_cannot_prove_change(self):
        static=dict(qa_results=[dict(status="CAPTURED",frames=frames[:1]*2)])
        from ticket_qa import VisualGap
        with self.assertRaises(VisualGap):
            self.run_check([good],[static])
        self.d.check.assert_called_once()

    def test_negative_is_final(self):
        self.assertTrue(self.run_check([good],[captured],"FAIL"))
        self.assertEqual(self.d.generate.call_count,2)
