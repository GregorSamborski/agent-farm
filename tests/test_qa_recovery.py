import json,sys,unittest,httpx
from unittest.mock import Mock,patch
import recovery


class RecoveryBudget(unittest.TestCase):
    def test_limit(self):
        huge='ż"\\'*30000
        for n in (8192,16384):
            packet=recovery.diagnosis_packet(Mock(context_tokens=n),dict(
                task=dict(task="edit",check="mobile",history=huge),error="overflow",
                brief=huge,reads=huge,diff=huge,history=[huge],candidate=huge))
            self.assertLessEqual(len(json.dumps(packet)),(n-4096)*2)
            self.assertEqual(packet["task"],dict(task="edit",check="mobile"))
            self.assertEqual(packet["error"],"overflow")

    def test_resume(self):
        state=dict(incidents=[dict(step=3,error="Final review: navigation")],
                   responsive_review={"width":390})
        self.assertIn("390",recovery.resume_feedback(state,3)[0])
        self.assertFalse(recovery.resume_feedback(state,2))
        state["workspace_checkpoint"]={"candidate":{"body":{}}}
        self.assertFalse(recovery.resume_feedback(state,3))

    def test_advisory_failure(self):
        for status in (400,503):
            d=Mock()
            d.generate.side_effect=httpx.HTTPStatusError("error",request=Mock(),response=httpx.Response(status))
            b=Mock(context_tokens=16384,prompt="brief",diagnostician="local")
            state=dict(reviews=[],log=[])
            with patch.dict(sys.modules,developer=d):
                args=(b,state,dict(tries=2,task="edit"),3,"dev",ValueError("broken"),Mock(),{},True)
                if status==400:recovery.diagnose(*args)
                else:self.assertRaises(httpx.HTTPStatusError,recovery.diagnose,*args)
            self.assertIn("broken",state["incidents"][-1]["error"])
