from tests.legacy import test_manager as tm
from tests.legacy.test_manager import developer,output,plan,ticket,decision,FILES,OK,patch,jobs
def opinion(d="reopen",quote="let x=0;"):
    return output(dict(decision=d,step=1,reason="counter remains zero",file="app.js",quote=quote))
class Council(tm.TestCase):
    setUp=tm.Team.setUp
    def run_case(self,answers,n=1):
        self.brief.update(diagnostician="review",restarts=n)
        key=self.client.post("/projects",json=self.brief).json()["id"]
        with patch.object(developer,"generate",side_effect=[plan(ticket("Base")),FILES,decision("accept"),*answers]),patch.object(developer,"check",return_value=OK):
            jobs.execute.run(key)
        resp=self.client.get("/projects/"+key+"/log")
        self.assertIn("Example-"+key[:8],resp.headers["content-disposition"])
        return resp.json()["result"]
    def test_pass(self):
        r=self.run_case([opinion("pass")])
        self.assertEqual(r["final_review"]["status"],"pass")
        self.assertNotIn("restart_id",r)
    def test_vote(self):
        r=self.run_case([opinion()]*4)
        self.assertEqual(r["final_review"]["status"],"reopened")
        self.assertEqual(len(r["remaining"]),1)
        self.assertIn("restart_id",r)
        self.assertEqual(r["next_team"]["restarts"],0)
    def test_invalid(self):
        r=self.run_case([opinion(quote="invented!")])
        self.assertEqual(r["final_review"]["status"],"incomplete")
        self.assertNotIn("restart_id",r)
    def test_no(self):
        r=self.run_case([opinion(),opinion("pass"),"{}",opinion("pass")])
        self.assertTrue(r["passed"])
        self.assertEqual(r["final_review"]["status"],"upheld")
    def test_zero(self):
        r=self.run_case([opinion()]*4,0)
        self.assertNotIn("restart_id",r)
        self.assertFalse(r["passed"])
    def test_child(self):
        r=self.run_case([opinion()]*4)
        child=r["restart_id"]
        with patch.object(developer,"generate",side_effect=[tm.edit(0,1),decision("accept"),opinion("pass")]),patch.object(developer,"check",return_value=OK):
            jobs.execute.run(child)
        new=self.client.get("/tasks/"+child).json()["result"]
        self.assertTrue(new["passed"],new["log"][-5:])
        self.assertEqual(len(new["completed"]),2)
        self.assertEqual(new["final_review"]["status"],"pass")
    def test_dungeon(self):
        self.assertEqual(developer.manual_steps("Dungeon\n\n1. Keys\n\n2. Lives\n3. Bows\n4. HUD\n5. Levels\n6. Sound\n\nPreserve controls"),["Keys","Lives","Bows","HUD","Levels","Sound"])
    def test_schema(self):
        b=developer.Brief.model_validate(dict(self.brief,model="gpt-oss:20b"))
        with patch.object(developer.httpx,"post") as post:
            post.return_value=developer.httpx.Response(200,request=developer.httpx.Request("POST","http://ollama:11434/api/chat"),json={"message":{"content":opinion()}})
            for mode in ("final","ballot"):
                developer.generate(b,"test",{},mode)
                payload=post.call_args.kwargs["json"]
                self.assertEqual(payload["format"],developer.FinalOpinion.model_json_schema())
                self.assertEqual(payload["think"],"high" if mode=="final" else "low")
