from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
import adaptive as a
import httpx
from copy import deepcopy

class Adaptive(tm.TestCase):
    setUp=w.Builds.setUp
    start=w.Builds.start
    job=w.Builds.job

    def test_switch(self):
        self.brief.update(adaptive=True,smart_route=True,repairs=1,alternate="backup",thinking=dict(model="high",alternate="high"))
        seen=[]
        answers=iter([w.EMPTY,w.edit(("x.py","","broken =")),w.EMPTY,w.edit(("x.py","","x=1"))])
        def generate(b,*args):
            seen.append((b.model,getattr(b.thinking,b._think_slot)))
            return next(answers)
        with tm.patch.object(tm.developer,"thinking_modes",return_value=["low","high"]):
            result=self.job(generate)
        self.assertEqual(result["status"],"done",str(result)[-1000:])
        self.assertEqual(seen,[("dev","low")]*2+[("backup","high")]*2)
        past,speed=a.history("other",["backup","dev"])
        self.assertEqual([x["ok"] for x in past],[False,True])
        self.assertEqual(a.choose({},["dev","backup"],past,speed,set()),"backup")

    def test_speed(self):
        self.assertEqual(a.choose({},["a","b"],[],{"b":30,"a":10},set()),"b")
        rows=[dict(model=m,ok=True,seconds=s) for m,s in [("a",10),("b",60)]]
        self.assertEqual(a.choose({},["a","b"],rows,{},set()),"a")
        self.assertEqual(a.choose({},["a","b"],rows,{},{"a"}),"b")

    def test_budget(self):
        b=tm.developer.Brief(**self.brief,adaptive=True,context_tokens=65536,output_tokens=16384,thinking=dict(model="high"))
        calls=[]
        def request(b,args,timeout,stage=None):
            self.assertEqual(stage,op)
            calls.append(deepcopy(args))
            return httpx.Response(200,request=httpx.Request("POST","http://test"),json=dict(done_reason="length" if len(calls)==1 else "stop",message=dict(content="{}")))
        with tm.patch("recovery.request",request),tm.patch.object(tm.developer,"thinking_modes",return_value=["off","low","high"]):
            for op in ["ws_read","ws_edit","ws_tool"]:
                tm.developer._generate(b,"test",{},op)
        self.assertEqual([(x["options"]["num_predict"],x["think"]) for x in calls],[(1024,False),(2048,False),(8192,"high"),(512,False)])

    def test_ceiling(self):
        b=tm.developer.Brief(**self.brief,output_tokens=4096,context_tokens=8192)
        args=dict(options={},messages=[dict(role="user",content="{}")])
        self.assertEqual(a.configure(b,args,"ws_edit","off",["low","high"],None),("off",4096))
        self.assertEqual(args["options"]["num_predict"],4096)
