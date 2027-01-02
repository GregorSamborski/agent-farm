"""One inference request per local module QA call; unrelated retry policy unchanged."""
from contextvars import ContextVar
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import httpx
import recovery

class ModuleBudget(unittest.TestCase):
    def setUp(self):
        self.state={"log":[]}
        self.b=SimpleNamespace(model="local",workspace="project",autonomy=True,minutes=60)
        self.args={"model":"local","options":{"num_ctx":16384}}
        self.req=httpx.Request("POST","http://ollama:11434/api/chat")
        modules=patch.dict("sys.modules",developer=SimpleNamespace(call_state=ContextVar("s",default=self.state)))
        modules.start();self.addCleanup(modules.stop)
        profile=patch("inference_profile.configure",return_value=("id",8192,0))
        profile.start();self.addCleanup(profile.stop)
        notify=patch("inference_profile.notify")
        notify.start();self.addCleanup(notify.stop)

    def test_no_nested_retry_on_http_error(self):
        for stage in recovery.MODULE_QA_STAGES:
            for status in (500,503):
                with self.subTest(stage=stage,status=status),patch.object(recovery,"tracked_post",return_value=httpx.Response(status,request=self.req)) as post:
                    result=recovery.request(self.b,self.args,600,stage=stage)
                    self.assertEqual(result.status_code,status)
                    post.assert_called_once_with(self.state,self.b,self.args,120,force_stream=True)

    def test_timeout_and_shorter_user_limit(self):
        with patch.object(recovery,"tracked_post",side_effect=httpx.ReadTimeout("deadline")) as post:
            with self.assertRaises(httpx.ReadTimeout):recovery.request(self.b,self.args,45,stage="qa_program")
            post.assert_called_once_with(self.state,self.b,self.args,45,force_stream=True)

    def test_build_budget_shorter_than_qa_timeout(self):
        self.state["started"]=100
        with patch.object(recovery.time,"time",return_value=3680),patch.object(recovery,"tracked_post",return_value=httpx.Response(200,request=self.req)) as post:
            recovery.request(self.b,self.args,600,stage="qa_audit")
            post.assert_called_once_with(self.state,self.b,self.args,20,force_stream=True)

    def test_other_stages_keep_retry(self):
        responses=[httpx.Response(500,request=self.req),httpx.Response(200,request=self.req)]
        with patch.object(recovery,"tracked_post",side_effect=responses) as post,patch.object(recovery.time,"sleep"):
            self.assertEqual(recovery.request(self.b,self.args,600,stage="ws_read").status_code,200)
            self.assertEqual(post.call_count,2)
            self.assertEqual(post.call_args.kwargs,{})

if __name__=="__main__":unittest.main()
