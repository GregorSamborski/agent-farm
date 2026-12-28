import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from automatic_qa import Case, Item
import qa_scope
import visual_qa


class ButtonLabels(unittest.TestCase):
    def test_caption(self):
        for action in ("click", "hover"):
            item = Item(action=action, selector="css=button", value="Choice (60)")
            self.assertEqual(item.label, "Choice (60)")
            self.assertEqual(item.value, "")

    def test_preserve_other_fields(self):
        self.assertEqual(Item(action="click", selector="button", label="Keep", value="X").label, "Keep")
        self.assertEqual(Item(action="fill", selector="#name", value="X").value, "X")
        self.assertEqual(Item(action="click", selector="#game", x=1, y=2).label, "")
        self.assertEqual(Item(action="click", selector="button").label, "")

    def test_labeled_smoke_still_requires_visual_evidence(self):
        case = Case(name="Compare", steps=[dict(action="click", selector="button", value="Blue"),
                                          dict(action="drawn", selector="#game")]).model_dump(exclude_defaults=True)
        suite = [case]
        state = dict(log=[], qa_blueprint=dict(objectives=[dict(route="visual", expected="Compare colors")]))
        visual_qa.route_canvas(NS(visual_qa=True, automatic_qa=True), state,
                               dict(check="Compare colors"), suite, suite[:])
        self.assertEqual(suite, [case])
        self.assertEqual(state["qa_skipped"][0]["status"], "UNVERIFIED")

    def test_visibility_is_not_storage(self):
        b = NS(qa_model="qa", model_copy=lambda **k: None)
        case = dict(name="Check", steps=[dict(action="visible", selector="#status")])
        answer = json.dumps(dict(matches=[dict(case=1, ticket=1, evidence="direct", reason="ok")]))
        with patch.dict("sys.modules", developer=NS(generate=lambda *a: answer)):
            for goal, status in [("Store configuration data", "partial"), ("Show status", "direct")]:
                results = qa_scope.evaluate(b, [dict(task="Setup", check=goal)], [case], lambda *a: None)
                self.assertEqual(results[0].evidence, status)
