import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock

import visual_qa as v
from ticket_qa import Blocked


class CanvasRoute(unittest.TestCase):
    def setUp(self):
        self.b = NS(visual_qa=True, automatic_qa=True, prompt="Compare shapes", model_copy=lambda **k: None)
        self.ticket = dict(task="Towers", check="Different colors")
        self.case = dict(name="Colors", steps=[dict(action="click", selector="button"),
                                                dict(action="drawn", selector="#game")])
        self.state = dict(log=[], qa_blueprint=dict(
            objectives=[dict(expected="Different colors", route="visual")],
            visible=[dict(tag="button", label=x) for x in ("Basic", "Rapid")]))
        self.suite = [self.case]

    def route(self):
        return v.route_canvas(self.b, self.state, self.ticket, self.suite, self.suite[:])

    def test_require_frame_review(self):
        self.assertEqual(self.route(), [])
        self.assertEqual(self.state["qa_skipped"][0]["status"], "UNVERIFIED")
        with patch.object(v, "inspect", return_value=[]), self.assertRaises(Blocked):
            v.inspect_ticket(self.b, self.state, self.ticket, {}, "", {}, print)

    def test_protect_prior_and_specific_cases(self):
        self.state["qa_previous"] = 1
        self.assertEqual(self.route(), [self.case])
        self.state["qa_previous"] = 0
        self.case["steps"].insert(1, dict(action="text", selector="#score", value="10"))
        self.assertEqual(self.route(), [self.case])

    def test_no_route_without_vision_or_ambiguity(self):
        self.b.visual_qa = False
        self.assertEqual(self.route(), [self.case])
        self.b.visual_qa = True
        self.case["steps"][0]["label"] = "Basic"
        self.assertEqual(self.route(), [self.case])

    def test_label_retry_then_evidence(self):
        self.route()
        frames = [dict(image=x) for x in ("a", "b", "c")]
        d = NS(check=Mock(return_value=dict(qa_results=[dict(status="CAPTURED", frames=frames)])),
               generate=Mock(side_effect=[
                   json.dumps(dict(steps=self.case["steps"][:1])),
                   json.dumps(dict(steps=[dict(action="click", selector="button", label=x)
                                         for x in ("Basic", "Rapid")])),
                   json.dumps(dict(findings=[dict(target=0, status="PASS", frames=[2, 3], observation="appearance", covers_target=True,
                                                   evidence="Blue and red towers")]))]))
        with patch.dict("sys.modules", developer=d), patch.object(v, "choose", return_value=("model","vision")):
            errors = v.inspect_ticket(self.b, self.state, self.ticket, {"page": {"data": ""}},
                                      "page", {"image": "a"}, lambda *args: None)
        self.assertEqual(errors, [])
        self.assertEqual(d.generate.call_count, 3)
        self.assertEqual(d.check.call_args.kwargs["cases"][0]["steps"][1]["label"], "Rapid")
        self.assertTrue(self.state["qa_skipped"])
