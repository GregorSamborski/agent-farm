from tests.legacy import test_workspace_build as w
from tests.legacy.test_workspace_build import tm
from tests.legacy import test_workspace_web as web
from tests.legacy import test_automatic_qa as q

ADVICE=tm.output(dict(owner="Developer",cause="Syntax error",previous_failure="Invalid source",strategy="Use a complete assignment",verify="Check syntax"))
PLAN=tm.output(dict(target="Alternate",reason="Use a different approach"))
PASS=tm.output(dict(decision="pass",reason="Checks passed"))
BAD=w.edit(("two.py","","a="))
GOOD=w.edit(("two.py","","a=2"))

class Restart(tm.TestCase):
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    def setUp(self):
        w.Builds.setUp(self)
        self.brief.update(restarts=1,diagnostician="review",prompt="Build module")
    def test_limit(self):
        self.brief.update(restarts=2)
        r=self.job([w.EMPTY,BAD,ADVICE,w.EMPTY,BAD,ADVICE,w.EMPTY,BAD])
        self.assertEqual(r["status"],"paused")
        self.assertEqual(len(r["result"]["restart_history"]),2)
        self.assertFalse((self.root/"two.py").exists())
    def test_disabled(self):
        self.brief.update(restarts=0)
        r=self.job([w.EMPTY,BAD])
        self.assertEqual(r["status"],"paused")
        self.assertFalse(r["result"].get("restart_history"))
    def test_keep_commit_and_reassign(self):
        self.brief.update(prompt="1. Create module\n2. Add another module",manager="boss",alternate="backup")
        replies=iter([tm.plan(tm.ticket("Create module"),tm.ticket("Add another module")),w.EMPTY,w.edit(("one.py","","a=1")),tm.decision("accept"),
            w.EMPTY,BAD,ADVICE,PLAN,w.EMPTY,GOOD,tm.decision("accept"),PASS])
        writers=[]
        def answer(b,instruction,data,plan):
            if plan=="ws_edit":writers.append(b.model)
            return next(replies)
        before=self.history()["main"]
        r=self.job(answer)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(writers,["dev","dev","backup"])
        self.assertEqual(len(r["result"]["commits"]),2)
        self.assertEqual(self.history()["main"],before)
        self.assertEqual((self.root/"one.py").read_text(),"a=1")
    def test_force_stop(self):
        key=self.start()
        def answer(b,instruction,data,plan):
            if plan=="ws_read":return w.EMPTY
            self.client.post("/projects/"+key+"/force-stop").raise_for_status()
            return BAD
        with tm.patch.object(tm.developer,"generate",side_effect=answer) as gen:
            tm.jobs.execute.run(key)
        self.assertEqual(gen.call_count,2)
        self.assertEqual(self.client.get("/tasks/"+key).json()["result"]["pause_origin"],"force_stop")
    def test_unsure(self):
        self.brief.update(prompt="Verify game state",automatic_qa=True)
        web.Web.files(self)
        self.client.post(self.url+"/git",json={"action":"commit","message":"base","version":self.history()["version"]}).raise_for_status()
        unsure=tm.output(dict(decision="unsure",reason="Need evidence"))
        with tm.patch.object(tm.developer,"check",return_value=q.PASS):
            r=self.job([q.PLAN,q.SCOPE,unsure,ADVICE,q.PLAN,q.SCOPE,PASS])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertFalse(r["result"]["commits"])
        self.assertEqual(len(r["result"]["restart_history"]),1)
    def test_user_pause(self):
        key=self.start()
        def answer(b,instruction,data,plan):
            if plan=="ws_read":return w.EMPTY
            self.client.post("/projects/"+key+"/pause").raise_for_status()
            return BAD
        with tm.patch.object(tm.developer,"generate",side_effect=answer) as gen:
            tm.jobs.execute.run(key)
        self.assertEqual(gen.call_count,2)
        r=self.client.get("/tasks/"+key).json()
        self.assertEqual(r["status"],"paused")
        self.assertFalse(r["result"].get("restart_history"))

    def test_manual_edit(self):
        def answer(b,instruction,data,plan):
            if plan=="ws_read":return w.EMPTY
            (self.root/"manual.txt").write_text("keep")
            return BAD
        r=self.job(answer)
        self.assertEqual(r["status"],"paused")
        self.assertFalse(r["result"].get("restart_history"))
        self.assertEqual((self.root/"manual.txt").read_text(),"keep")
