import unittest
from unittest.mock import patch
from tests.legacy import test_manager as tm
d=tm.developer

class Guards(unittest.TestCase):
    setUp=tm.Team.setUp
    run_job=tm.Team.run_job

    def test_think(self):
        b=d.Brief(**self.brief)
        b.thinking.model="on"
        def reply(status,data):
            return d.httpx.Response(status,json=data,request=d.httpx.Request("POST","http://ollama"))
        ok=reply(200,{"message":{"content":"yes"}})
        token=d.unsupported_think.set(set())
        self.addCleanup(d.unsupported_think.reset,token)
        with patch.object(d,"thinking_modes",return_value=["off","on"]), patch.object(d.httpx,"post") as post:
            post.side_effect=[reply(400,{"error":"model does not support thinking"}),ok,ok]
            for i in range(2):
                self.assertEqual(d.generate(b,"test",{}),"yes")
            self.assertEqual([x.kwargs["json"].get("think","absent") for x in post.call_args_list],[True,"absent","absent"])

    def test_other_error(self):
        with patch.object(d,"thinking_modes",return_value=["off","on"]), patch.object(d.httpx,"post") as post:
            post.return_value=d.httpx.Response(400,json={"error":"invalid format"},request=d.httpx.Request("POST","http://ollama"))
            with self.assertRaises(d.httpx.HTTPStatusError):
                d.generate(d.Brief(**self.brief),"test",{})
            self.assertEqual(post.call_count,1)

    def test_cycle(self):
        guard=d.RepairLoop()
        self.assertEqual([guard.observe(1,"review",[x]) for x in "abab"],[None,None,None,"ABAB"])
        self.assertIsNone(guard.observe(2,"review",["a"]))

    def test_review_pause(self):
        self.brief.update(reviewer="review",alternate="")
        answers=[tm.plan(tm.ticket("Base"))]
        for i in range(3):
            answers.extend([tm.FILES if not i else tm.edit(i-1,i),tm.review("broken line "+str(i)),tm.decision("retry")])
        _,r,status=self.run_job(answers,[tm.OK]*3)
        self.assertEqual(status,"paused")
        self.assertEqual(r["pause_origin"],"repair_loop")

    def test_review_handoff(self):
        self.brief.update(reviewer="review")
        answers=[tm.plan(tm.ticket("Base"))]
        for i in range(3):
            answers.extend([tm.FILES if not i else tm.edit(i-1,i),tm.review("broken"),tm.decision("retry")])
        answers.extend([tm.edit(2,3),tm.review(),tm.decision("accept")])
        _,r,status=self.run_job(answers,[tm.OK]*4)
        self.assertEqual(status,"done")
        self.assertEqual(r["memory"][0]["owner"],"backup")
