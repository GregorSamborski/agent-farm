import base64
import io
import json
import os
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import httpx
from PIL import Image
import inference_profile as ip
import recovery
import visual_qa


def picture():
    out=io.BytesIO()
    Image.new("RGB",(960,600),"blue").save(out,"JPEG")
    return base64.b64encode(out.getvalue()).decode()


def payload():
    return dict(model="local",messages=[dict(content="prompt",images=[picture()])],
                options=dict(num_ctx=65536,num_predict=4096))


def answer(status,ids):
    return json.dumps(dict(findings=[dict(target=0,status=status,frames=ids,observation="appearance",covers_target=True,evidence="two views")]))


class Profiles(unittest.TestCase):
    def setUp(self):
        self.b=NS(workspace="w",model="local",autonomy=True,adaptive=True,context_tokens=65536)
        self.state=dict(log=[])
        self.d=NS(call_state=NS(get=lambda:self.state))
        self.saved={}
        def memory(key,settings=None):
            if settings:self.saved[key]=settings
            return self.saved.get(key,{})
        store=patch.object(ip,"profile",side_effect=memory)
        store.start()
        self.addCleanup(store.stop)

    def test_classifier(self):
        for status,body,kind in [(500,"cudaMalloc failed: out of memory","gpu"),
                (500,"requires more system memory","ram"),(500,"failed to process mtmd chunk","server"),
                (400,"context length exceeded","context"),(429,"busy","limit")]:
            self.assertEqual(ip.classify(status,body),kind)

    def test_visual_budget_and_reuse(self):
        calls=[]
        def post(state,b,args,timeout):
            data=base64.b64decode(args["messages"][-1]["images"][0])
            calls.append((Image.open(io.BytesIO(data)).width,args["options"]["num_ctx"]))
            if len(calls)==1:return httpx.Response(500,text="cudaMalloc failed: out of memory SECRET")
            return httpx.Response(200,json=dict(message=dict(content="{}")))
        with patch.dict("sys.modules",developer=self.d),patch.object(recovery,"tracked_post",side_effect=post):
            for _ in range(2):
                recovery.request(self.b,payload(),30,"visual_review")
        self.assertEqual(calls,[(960,8192),(640,8192),(640,8192)])
        self.assertNotIn("SECRET",str(self.state))
        self.assertEqual(self.state["resource_events"][-1]["action"],"Inference resumed")
        self.assertNotIn("prompt",str(self.saved))

    def test_text_reduction_respects_input(self):
        args=payload()
        args["messages"]=[dict(content="a"*20000)]
        _,floor,width=ip.configure(self.b,args,"ws_edit",self.state)
        self.assertEqual(args["options"]["num_ctx"],65536)
        ip.reduce_load(args,floor,width)
        self.assertEqual(args["options"]["num_ctx"],16384)
        self.assertIsNone(ip.reduce_load(args,floor,width)[1])

    def test_isolation(self):
        a=ip.key("x","review",1)
        with patch.dict(os.environ,FARM_HARDWARE_PROFILE="gpu-2"):
            self.assertNotEqual(a,ip.key("x","review",1))
        self.assertNotEqual(a,ip.key("x","review",2))
        self.assertNotEqual(a,ip.key("x","plan",1))

    def test_pair_conflict_and_reuse(self):
        frames=[dict(image=str(i)) for i in range(3)]
        self.d.generate=Mock(side_effect=[ip.VisualCapacity(),answer("PASS",[1,2]),answer("FAIL",[2,3]),
                                          ip.VisualCapacity(),answer("PASS",[1,2]),answer("PASS",[2,3]),
                                          answer("PASS",[1,2]),answer("PASS",[2,3])])
        for expected in ["UNVERIFIED","PASS","PASS"]:
            result=visual_qa.review_frames(self.d,self.b,"",{},frames,[0],self.state,lambda *a:None)
            self.assertEqual(result[0].status,expected)
        self.assertEqual(self.d.generate.call_count,8)

    def test_no_retry_without_autonomy(self):
        self.b.autonomy=False
        with patch.dict("sys.modules",developer=self.d),patch.object(recovery,"tracked_post",
                return_value=httpx.Response(500,text="out of memory")) as send:
            r=recovery.request(self.b,payload(),30,"visual_plan")
        self.assertEqual(r.status_code,500)
        send.assert_called_once()
        self.assertFalse(self.saved)


class Storage(unittest.TestCase):
    def test_cross_build(self):
        import jobs
        engine=jobs.s.create_engine("sqlite://")
        jobs.inference_profiles.create(engine)
        with patch.object(jobs,"engine",engine):
            ip.profile("test",dict(context=8192,width=640))
            ip.profile("test",dict(context=8192,width=448))
            self.assertEqual(ip.profile("test")["width"],448)
            with engine.begin() as db:
                db.execute(jobs.inference_profiles.update().values(updated=0))
            self.assertFalse(ip.profile("test"))
