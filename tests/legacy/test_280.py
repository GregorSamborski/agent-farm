import json
from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
from unittest.mock import patch
j=tm.jobs

class Follow(tm.TestCase):
    start=w.Builds.start
    history=w.Builds.history
    def setUp(self):
        w.Builds.setUp(self)
        self.path=self.url+"/queue"
        self.key=self.start()

    def status(self):
        return self.client.get(self.path).json()

    def post(self,action="add",prompt="Next change",**args):
        data=dict(action=action,prompt=prompt,source=self.key,version=self.status()["version"])
        data.update(args)
        return self.client.post(self.path,json=data)

    def send(self,*a,**kw):
        r=self.post(*a,**kw)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def run_job(self,key,file):
        with patch.object(tm.developer,"generate",side_effect=[w.EMPTY,w.edit((file,"","x=1"))]):
            j.execute.run(key)
        result=self.client.get("/tasks/"+key).json()
        self.assertEqual(result["status"],"done",str(result)[-450:])
        return result["result"]["workspace_head"]

    def test_running(self):
        queued=[]
        def answer(b,instruction,data,plan):
            if plan=="ws_read":
                q=self.send(prompt="Second task")
                self.assertEqual(q["active"],self.key)
                queued.append(q["items"][0]["id"])
                return w.EMPTY
            return w.edit(("one.py","","x=1"))
        with patch.object(tm.developer,"generate",side_effect=answer):
            j.execute.run(self.key)
        task=self.client.get("/tasks/"+self.key).json()
        self.assertEqual(task["status"],"done",str(task)[-550:])
        q=self.status()
        self.assertEqual(q["active"],queued[0])
        with j.engine.connect() as db:
            b=json.loads(db.scalar(j.s.select(j.c.text).where(j.c.id==queued[0])))
        self.assertEqual(b["prompt"],"Second task")
        self.assertEqual(b["workspace_head"],task["result"]["workspace_head"])
        self.assertEqual(b["cards"],[])
        self.run_job(queued[0],"two.py")
        self.assertFalse(self.status()["active"])
        self.assertTrue((self.root/"one.py").exists() and (self.root/"two.py").exists())

    def test_order(self):
        a=self.send(priority="low")["items"][0]["id"]
        b=self.send(priority="high")["items"][0]["id"]
        c=self.send(priority="high")["items"][1]["id"]
        self.assertEqual(self.post("up",item=a).status_code,409)
        self.assertEqual([x["id"] for x in self.send("up",item=c)["items"]],[c,b,a])
        self.assertEqual(self.send("edit","New prompt",item=c,priority="normal")["items"][1]["prompt"],"New prompt")
        self.assertEqual(self.post("remove",item=c,version=0).status_code,409)
        self.assertEqual(len(self.send("remove",item=c)["items"]),2)
        self.assertEqual(self.client.post("/projects",json=self.brief).status_code,409)

    def test_pause(self):
        pending=self.send()["items"][0]["id"]
        self.send("pause")
        self.run_job(self.key,"a.py")
        self.assertTrue(self.status()["paused"])
        self.assertFalse(self.status()["active"])
        self.assertEqual(self.send("resume")["active"],pending)

    def test_stop(self):
        pending=self.send()["items"][0]["id"]
        self.client.post("/projects/"+self.key+"/force-stop").raise_for_status()
        q=self.status()
        self.assertTrue(q["paused"])
        self.assertEqual(q["items"][0]["id"],pending)
        self.assertEqual(self.client.get("/tasks/"+pending).status_code,404)
        self.assertEqual(self.send("resume")["active"],pending)

    def test_failure(self):
        self.send()
        with patch("build_control.execute_build",side_effect=RuntimeError("boom")):j.execute.run(self.key)
        self.assertTrue(self.status()["paused"])
        self.assertEqual(len(self.status()["items"]),1)

    def test_dirty(self):
        self.send("pause")
        self.send()
        self.run_job(self.key,"a.py")
        (self.root/"manual.txt").write_text("keep")
        self.assertEqual(self.post("resume").status_code,409)
        self.assertEqual(len(self.status()["items"]),1)
        self.assertTrue(self.status()["paused"])

    def test_idle(self):
        self.run_job(self.key,"a.py")
        q=self.send()
        self.assertTrue(q["active"])
        self.assertEqual(len(q["items"]),0)
        self.assertEqual(self.post(prompt="  ").status_code,422)
        self.assertEqual(self.post(source="missing").status_code,404)

    def test_protect_source(self):
        self.send()
        self.client.post("/projects/"+self.key+"/force-stop").raise_for_status()
        resp=self.client.post("/projects/delete",json=dict(root=self.key,ids=[self.key],confirmation="DELETE PROJECT"))
        self.assertEqual(resp.status_code,409,resp.text)
        self.assertIn("waiting task",resp.text)

    def test_no_interference(self):
        other=self.client.post("/workspaces",json={"name":"Elsewhere"}).json()["id"]
        elsewhere=self.client.post("/projects",json=dict(self.brief,workspace=other)).json()["id"]
        self.assertEqual(self.post(source=elsewhere).status_code,409)
        self.send()
        self.run_job(elsewhere,"other.py")
        self.assertEqual(self.status()["active"],self.key)
        self.assertEqual(len(self.status()["items"]),1)
