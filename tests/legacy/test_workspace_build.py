import tempfile
from pathlib import Path
from tests.legacy import test_manager as tm
import farm_workspace as ws
import workspace_build as wb


def edit(*rows):
    return tm.output(dict(edits=[dict(path=p,search=s,replace=r) for p,s,r in rows]))


def read(*paths):
    return tm.output(dict(reads=[dict(path=path) for path in paths]))


def replace(path, text):
    return tm.output(dict(edits=[dict(path=path, mode="whole", first=0, last=0, replace=text)]))


EMPTY=tm.output(dict(reads=[]))


class Builds(tm.TestCase):
    def setUp(self):
        tm.Team.setUp(self)
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        patch=tm.patch.object(ws,"ROOT",Path(td.name))
        patch.start()
        self.addCleanup(patch.stop)
        self.w=self.client.post("/workspaces",json={"name":"Test"}).json()["id"]
        self.root=ws.ROOT/self.w
        self.url="/workspaces/"+self.w
        self.brief.update(workspace=self.w,manager="",alternate="",repairs=0)

    def start(self):
        r=self.client.post("/projects",json=self.brief)
        self.assertEqual(r.status_code,202,r.text)
        return r.json()["id"]

    def job(self,replies):
        key=self.start()
        with tm.patch.object(tm.developer,"generate",side_effect=replies):
            tm.jobs.execute.run(key)
        return self.client.get("/tasks/"+key).json()

    def history(self):
        return self.client.post(self.url+"/git",json={}).json()

    def test_multi(self):
        self.brief["prompt"]="1. Create module\n2. Edit module"
        before=self.history()
        r=self.job([EMPTY,edit(("lib/x.py","","x=1"),("info.json","","{}")),
                    tm.output(dict(reads=[dict(path="lib/x.py",find="x=")])),
                    edit(("lib/x.py","x=1","x=2"))])
        self.assertEqual(r["status"],"done",r)
        self.assertEqual((self.root/"lib/x.py").read_text(),"x=2")
        after=self.history()
        self.assertEqual(after["main"],before["main"])
        self.assertFalse(after["dirty"])
        self.assertEqual(len(after["history"]),3)

    def test_partial(self):
        self.brief["prompt"]="1. Create module\n2. Invalid change"
        r=self.job([EMPTY,edit(("one.py","","a=2")),EMPTY,edit(("two.py","","a="))])
        self.assertEqual(r["status"],"paused")
        self.assertTrue((self.root/"one.py").exists())
        self.assertFalse((self.root/"two.py").exists())
        self.assertEqual(len(self.history()["history"]),2)

    def test_refuse(self):
        for path in ("../escape",".env","index.html","a/.ssh/x"):
            r=self.job([EMPTY,edit((path,"","test"))])
            self.assertEqual(r["status"],"paused",r)
        self.assertFalse(self.history()["dirty"])

    def test_conflict(self):
        def answer(b,instruction,data,plan):
            if plan=="ws_read":
                return EMPTY
            self.client.put(self.url+"/file",json=dict(path="manual",content="keep"))
            return edit(("new.py","","x=3"))
        r=self.job(answer)
        self.assertEqual(r["status"],"paused",r)
        self.assertFalse((self.root/"new.py").exists())
        self.assertEqual((self.root/"manual").read_text(),"keep")
        self.assertEqual(self.client.post("/projects",json=self.brief).status_code,409)

    def test_manager_review(self):
        self.brief.update(manager="boss",reviewer="review",repairs=1)
        r=self.job([tm.plan(tm.ticket("Counter")),EMPTY,edit(("x.py","","x=0")),
                    tm.review("wrong"),tm.decision("retry"),EMPTY,edit(("x.py","","x=1")),
                    tm.review(),tm.decision("accept")])
        self.assertEqual(r["status"],"done",r)
        self.assertEqual(len(self.history()["history"]),2)

    def test_force(self):
        key=self.start()
        def answer(*args):
            if args[3]=="ws_read":
                return EMPTY
            self.client.post("/projects/"+key+"/force-stop")
            return edit(("x.py","","x=1"))
        with tm.patch.object(tm.developer,"generate",side_effect=answer):
            tm.jobs.execute.run(key)
        self.assertFalse((self.root/"x.py").exists())
        self.assertEqual(len(self.history()["history"]),1)

    def test_partial_read(self):
        (self.root/"large.py").write_text("a"*12000+"\nneedle")
        r=wb.excerpts(self.root,wb.Selection(reads=[wb.Read(path="large.py",find="needle")]),["large.py"])
        self.assertIn("needle",r[0]["text"])
        self.assertLessEqual(len(r[0]["text"]),6000)
