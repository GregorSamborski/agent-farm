import unittest
from unittest.mock import Mock,patch
import qa_lab, farm_team,ticket_qa

class Direct(unittest.TestCase):
    def setUp(self):
        self.t=dict(task="Add variants",check="Read src/enemy.js and construct each variant. Assert speed ratios.")
        self.s=dict(qa_candidate_planning=True,log=[],tickets=[self.t],qa_cases=[])
    def test_scope(self):
        self.assertTrue(qa_lab.module_goal(self.s,self.t,[]))
        for flag in ("operator_qa","requires_frames","visual_goal","module_test"):
            self.assertFalse(qa_lab.module_goal(self.s,dict(self.t,**{flag:True}),[]))
        self.assertFalse(qa_lab.module_goal(self.s,dict(self.t,task="Click the canvas"),[]))
    def test_no_proxy(self):
        self.t["lab_inconclusive"]="Baseline module probe: missing observations"
        with patch("qa_lab.run",return_value=[]),patch("ticket_qa.repair_probe") as repair:
            with self.assertRaisesRegex(ticket_qa.Blocked,"Baseline module probe: missing observations"):
                farm_team.prepare_checks(Mock(autonomy=True),self.s,self.t,1,[],{},"",[],{},Mock(),Mock(),False,{},"",[])
            repair.assert_not_called()
    def test_replace_only_current_proxy(self):
        suite=[dict(name="saved"),dict(name="proxy",steps=[])]
        self.s.update(qa_cases=suite,qa_previous=1,qa_bindings={"proxy":self.t["task"]},
                      workspace_checkpoint={"candidate":{"body":{"diff":"abc"}}})
        self.t.update(lab_tried="abc",qa_plan_attempted=True)
        b=Mock(autonomy=True,qa_model="qa",reviewer="critic",model="qa")
        replies=['{"method":"browser","body":"","purpose":"wave"}',
                 '{"method":"javascript","body":"return []","purpose":"test"}',
                 '{"decision":"approve","reason":"Valid contract"}',
                 '{"decision":"complete","reason":"checked"}']
        rows=[dict(speed=dict(actual=n,expected=2)) for n in (1,2)]
        with patch("delegation.available",return_value=["qa","critic"]),patch("delegation.local",return_value=True),patch("developer.generate",side_effect=replies),patch("qa_lab.sample",side_effect=rows):
            proof=qa_lab.run_single(b,self.s,self.t,suite,{"src/enemy.js":{"data":""}},"",[],{},lambda:(None,{}),Mock(),False)
        self.assertEqual(proof[0]["status"],"PASS")
        self.assertEqual(suite,[dict(name="saved")])
