"""Independent, local visual recovery must not convert uncertainty into a pass."""
import copy
import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import foreman_control as fc
import visual_qa as v


class VisualRecovery(unittest.TestCase):
    def setUp(self):
        self.b=NS(model="primary",vision_model="primary",qa_model="other",
                  autonomy=True,delegation=True,workspace="workspace")
        self.other=NS(model="other")
        self.frames=[dict(image="frame1",session=1,action="start"),
                     dict(image="frame2",session=2,action="start")]
        self.data=dict(targets=[dict(target=0,name="Modern layout")],pixel_measurements=[],
                       automatic_observations=[])
        self.state=dict(log=[],visual_model="primary")
        self.backup=Mock(return_value=self.other)
        self.d=NS(generate=Mock())

    def response(self,status="PASS",observation="appearance",covers=True,frames=None):
        return json.dumps(dict(findings=[dict(target=0,status=status,observation=observation,
                    covers_target=covers,frames=frames or [1,2],evidence="Visible gradient and intact layout")]))

    def review(self):
        return v.review_frames(self.d,self.b,"review",self.data,self.frames,[0],
                               self.state,lambda *a:None,backup=self.backup)[0]

    def test_explicit_primary_permits_configured_local_delegation(self):
        with patch.object(v,"supports_vision",side_effect=lambda m:m in ("primary","other")):
            self.assertEqual(v.choose(self.b),("vision_model","primary"))
            self.assertEqual(v.choose(self.b,exclude=("primary",)),("qa_model","other"))
            self.b.delegation=False
            with self.assertRaises(ValueError):v.choose(self.b,exclude=("primary",))

    def test_same_frames_independent_grounded_review(self):
        self.d.generate.side_effect=[self.response(observation="uncertain"),self.response()]
        result=self.review()
        self.assertEqual(result.status,"PASS")
        self.assertEqual(result.observation,"appearance")
        self.assertEqual(self.d.generate.call_count,2)
        self.assertEqual(self.d.generate.call_args_list[0].args[2]["_images"],
                         self.d.generate.call_args_list[1].args[2]["_images"])
        self.assertEqual(self.state["independent_visual_review"]["outcome"],"PASS")

    def test_second_uncertain_is_not_a_pass(self):
        self.d.generate.side_effect=[self.response(observation="uncertain")]*2
        self.assertEqual(self.review().status,"UNVERIFIED")

    def test_confirmed_failure_is_not_rejudged(self):
        self.d.generate.return_value=self.response(status="FAIL")
        self.assertEqual(self.review().status,"FAIL")
        self.backup.assert_not_called()

    def test_incomplete_capture_cannot_be_approved_by_backup(self):
        self.state["visual_incomplete_sessions"]=[2]
        self.d.generate.return_value=self.response()
        self.assertEqual(self.review().status,"UNVERIFIED")
        self.backup.assert_not_called()

    def test_missing_citations_and_scope_cannot_pass(self):
        self.d.generate.side_effect=[self.response(observation="uncertain"),
                                    self.response(covers=False,frames=[99])]
        self.assertEqual(self.review().status,"UNVERIFIED")

    def test_legacy_shared_scope_separates_browser_from_visual(self):
        base="qa:fp:0:observed-v1"
        actions=["replan","delegate_plan_diagnostician","replan",
                 "delegate_plan_diagnostician","new_sequence","source_guided"]
        history=[dict(scope=base,action=action) for action in actions]
        self.assertEqual(len(fc.phase_history(history,base)),4)
        visual=base+":visual"
        self.assertEqual(len(fc.phase_history(history,visual)),2)
        self.assertLess(len(fc.phase_history(history,visual)),fc.MAX_DECISIONS)

    def test_visual_identity_ignores_changed_description_and_capture_timing(self):
        fact=dict(selector="#team",in_viewport=True,truncated=False,rect=[0,0,500,500])
        finding=dict(name="Layout",status="UNVERIFIED",observation="uncertain",covers_target=True,
                     evidence="First wording",frame_trace=[dict(number=1,ms=20,scroll_evidence=fact)])
        same=copy.deepcopy(finding)
        same["evidence"]="Second wording"
        same["covers_target"]=False
        same["observation"]="appearance"
        same["frame_trace"][0]["number"]=3
        same["frame_trace"][0]["ms"]=200
        self.assertEqual(fc.visual_failure([finding],[]),fc.visual_failure([same],[]))
        same["frame_trace"][0]["scroll_evidence"]["in_viewport"]=False
        self.assertNotEqual(fc.visual_failure([finding],[]),fc.visual_failure([same],[]))


if __name__=="__main__":
    unittest.main()
