import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
import visual_qa as qa


def answer(*ids, observation="appearance", status="PASS", frames=(1, 2)):
    return json.dumps(dict(findings=[dict(target=i, status=status, frames=frames,
                                          observation=observation, covers_target=True, evidence="Tower appeared") for i in ids]))


class Retry(unittest.TestCase):
    def assess(self, *answers):
        self.state = {"log": []}
        self.generate = Mock(side_effect=answers)
        return qa.review_frames(SimpleNamespace(generate=self.generate), SimpleNamespace(),
                                "Check", {}, [{"image":"a"}, {"image":"b"}],
                                [0], self.state, Mock())[0].status

    def test_corrected(self):
        self.assertEqual(self.assess(answer(1), answer(0)), "PASS")
        a, b = self.generate.call_args_list
        self.assertEqual(a.args[2]["_images"], b.args[2]["_images"])
        self.assertIn("missing=[0], unexpected=[1]", b.args[1])
        self.assertEqual(self.state["visual_review_errors"][0]["raw"], answer(1))

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplicate=.+0"):
            self.assess(answer(), answer(0,0))
        self.assertEqual(self.generate.call_count, 2)

    def test_invalid_schema(self):
        self.assertEqual(self.assess("x"*5000, answer(0)), "PASS")
        self.assertEqual(len(self.state["visual_review_errors"][0]["raw"]), 4096)

    def test_fail(self):
        self.assertEqual(self.assess(answer(0,status="FAIL")), "FAIL")

    def test_uncertain(self):
        self.assertEqual(self.assess(answer(0,status="UNVERIFIED")), "UNVERIFIED")

    def test_bad_frame(self):
        self.assertEqual(self.assess(answer(0,frames=[1,7])), "UNVERIFIED")

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            self.assess(TimeoutError())

    def test_missing_observation_is_unverified(self):
        raw = json.loads(answer(0))
        del raw["findings"][0]["observation"]
        self.assertEqual(self.assess(json.dumps(raw)), "UNVERIFIED")
