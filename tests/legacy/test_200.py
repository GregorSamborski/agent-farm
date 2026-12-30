from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
import adaptive,recovery,httpx
from unittest.mock import patch

class Profiles(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    def brief_obj(self,**kwargs):
        return tm.developer.Brief(**dict(self.brief,prefer_loaded=True,**kwargs))
    def test_choice(self):
        state=dict(log=[],dev_board=[dict(model="dev",score=50),dict(model="backup",score=45)])
        with patch("adaptive.loaded",return_value={"backup"}):
            for mode,want in [("fast","backup"),("balanced","dev"),("quality","dev")]:
                self.assertEqual(adaptive.prefer(self.brief_obj(profile=mode),state,set(),"dev"),want)
            state["dev_board"][1]["score"]=50
            self.assertEqual(adaptive.prefer(self.brief_obj(profile="quality"),state,set(),"dev"),"backup")
            self.assertEqual(adaptive.prefer(self.brief_obj(),state,{"backup"},"dev"),"dev")
    def test_ps(self):
        resp=httpx.Response(200,request=httpx.Request("GET","http://test"),json=dict(models=[
            dict(name="cpu",size_vram=0),dict(name="small",size_vram=1,context_length=8192),
            dict(name="backup",size_vram=512,context_length=65536)]))
        with patch("httpx.get",return_value=resp):
            self.assertEqual(adaptive.loaded(65536),{"backup"})
        with patch("httpx.get",side_effect=httpx.ConnectError("offline")):
            self.assertIsNone(adaptive.loaded(65536))
    def test_fast(self):
        self.brief.update(alternate="backup",profile="fast",smart_route=True,prefer_loaded=True,tool_rounds=4,delegation=True,self_review=True)
        with patch("adaptive.loaded",return_value={"backup"}):
            r=self.job([w.EMPTY,w.edit(("ok.py","","a=1"))])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        s=r["result"]
        self.assertEqual(s["warm_overrides"],1)
        self.assertEqual(s["tickets"][0]["owner"],"backup")
        self.assertEqual((s["tool_rounds"],s["self_review"],s["delegation"]),(1,False,False))
    def test_quality(self):
        self.brief.update(profile="quality",smart_route=True,thinking=dict(model="high"))
        seen=[]
        answers=iter([w.EMPTY,w.edit(("ok.py","","a=1")),tm.review()])
        def gen(b,*args):
            seen.append(b.thinking.model)
            return next(answers)
        with patch.object(tm.developer,"thinking_modes",return_value=["low","high"]):
            r=self.job(gen)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(seen,["high"]*3)
    def test_metrics(self):
        state={}
        with patch("farm_live.connect",return_value=None),patch("httpx.post",side_effect=[
          httpx.Response(200,json=dict(load_duration=1000000000,prompt_eval_duration=55,eval_duration=60)),
          httpx.Response(200,json=dict(load_duration=0)),httpx.Response(200,json={})]):
            for i in range(3):recovery.tracked_post(state,self.brief_obj(),{},10)
        m=state["model_usage"][0]
        self.assertEqual((m["load_duration"],m["load_duration_samples"],m["requests"]),(1000000000,2,3))
