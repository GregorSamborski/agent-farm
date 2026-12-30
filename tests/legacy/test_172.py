import json,io,tempfile,os
from unittest.mock import patch
from tests.legacy import test_manager as tm
import farm_live as live,recovery,httpx
from tests.legacy.test_manager import jobs

class Live(tm.TestCase):
    setUp=tm.Team.setUp

    def test_workspace(self):
        for i,ws in enumerate(["first","first","second",""]):
            with jobs.engine.begin() as db:
                db.execute(jobs.tasks.insert().values(id=str(i),agent="developer",created=i,due=0,attempts=0,status="done",text=json.dumps(dict(name="test1",workspace=ws))))
        rows=self.client.get("/projects").json()
        self.assertEqual([x["workspace"] for x in rows],["","second","first","first"])
        self.assertEqual(len(set(x["root"] for x in rows)),4)
        self.client.post("/projects/delete",json=dict(root="0",ids=["0"],confirmation="DELETE PROJECT")).raise_for_status()
        self.assertEqual(len(self.client.get("/projects").json()),3)

    def test_stream(self):
        brief=tm.developer.Brief(**self.brief,workspace="abc")
        data=[dict(message=dict(thinking="not for terminal")),dict(message=dict(content="Hello ")),dict(message=dict(content="świat"),done=True,eval_count=6,prompt_eval_count=7,eval_duration=2000000000)]
        with tempfile.TemporaryDirectory() as root,patch.object(live,"DIR",root),patch.object(live,"PATH",root+"/watch"):
            os.mkfifo(live.PATH,0o600)
            receiver=os.fdopen(os.open(live.PATH,os.O_RDONLY|os.O_NONBLOCK),"rb",buffering=0)
            self.addCleanup(receiver.close)
            state={"activity":{"role":"Reviewer"}}
            with patch.object(httpx,"stream") as stream:
                stream.return_value.__enter__.return_value=httpx.Response(200,request=httpx.Request("POST",live.URL),text="\n".join(map(json.dumps,data)))
                out=recovery.tracked_post(state,brief,dict(stream=False),5)
                self.assertTrue(stream.call_args.kwargs["json"]["stream"])
                self.assertEqual(out.json()["message"]["content"],"Hello świat")
            actual=receiver.read(8192).decode()
            self.assertIn("Reviewer",actual)
            self.assertIn("Hello świat",actual)
            self.assertIn("3.0 tok/s",actual)
            self.assertNotIn("not for terminal",actual)
            self.assertEqual(state["model_usage"][0]["output"],6)
            receiver.close()
            self.assertIsNone(live.connect())
    def test_incomplete(self):
        with patch.object(httpx,"stream") as stream,io.BytesIO() as sock:
            stream.return_value.__enter__.return_value=httpx.Response(200,text='{"message":{"content":"partial"}}')
            with self.assertRaisesRegex(ValueError,"Incomplete"):live.chat(sock,tm.developer.Brief(**self.brief),{},2,{})
    def test_escapes(self):
        self.assertNotIn(chr(27),live.safe(chr(27)+"[2J"))
