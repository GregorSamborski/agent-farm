import os
os.environ.setdefault("TEST_DB","sqlite://")
from pathlib import Path
import tempfile,json,unittest
from unittest.mock import patch
import jobs as j
import workspace_build as w
import workspace_checkpoint as cp
import developer as d
from workspace_git import Repo,WORK


class Crash(BaseException):pass


class Recovery(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        base=Path(td.name)
        self.root=base/"sample"
        self.root.mkdir()
        (self.root/"app.py").write_text("a=1\n")
        repo=Repo(self.root)
        repo.init()
        self.head=repo.git("rev-parse",WORK)
        self.b=d.Brief(workspace="sample",name="test",model="model",prompt="Update module",
                       workspace_head=self.head,repairs=2)
        engine=j.s.create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        j.meta.create_all(engine)
        for obj,key,value in [(j,"engine",engine),(w.ws,"ROOT",base)]:
            p=patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        with engine.begin() as db:
            db.execute(w.ws.spaces.insert().values(id="sample",name="sample",created=1))
            db.execute(j.tasks.insert().values(id="key",agent="developer",text=self.b.model_dump_json(),
                status="running",created=1,due=1,attempts=1))

    def crash(self):
        responses=['{"reads":[{"path":"app.py"}]}','{"edits":[{"path":"app.py","search":"a=1","replace":"a=2"}]}']
        with patch.object(d,"generate",side_effect=responses),patch("adaptive.delta",side_effect=Crash):
            with self.assertRaises(Crash):w.run("key",self.b,1)
        with j.engine.begin() as db:
            saved=db.scalar(j.s.select(j.c.result))
            db.execute(j.tasks.update().values(attempts=2))
        self.assertIn("candidate",saved["workspace_checkpoint"])
        self.assertEqual((self.root/"app.py").read_text(),"a=1\n")
        return saved

    def test_resume(self):
        saved=self.crash()
        saved["workspace_checkpoint"].update(seconds=70,repairs=1)
        with j.engine.begin() as db:db.execute(j.tasks.update().values(result=saved))
        with patch.object(d,"generate",side_effect=AssertionError("duplicate model call")):
            out=w.run("key",self.b,2)
        r=out["result"]
        self.assertEqual(out["status"],"done",r.get("pause_reason"))
        self.assertEqual(len(r["commits"]),1)
        self.assertEqual(r["tickets"][0]["tries"],1)
        self.assertEqual(r["workspace_checkpoint"]["repairs"],1)
        self.assertGreaterEqual(r["seconds"],70)
        self.assertNotIn("candidate",r["workspace_checkpoint"])
        self.assertEqual((self.root/"app.py").read_text(),"a=2\n")

    def test_conflict(self):
        self.crash()
        (self.root/"app.py").write_text("manual=1")
        self.assertEqual(w.run("key",self.b,2)["status"],"paused")
        self.assertEqual((self.root/"app.py").read_text(),"manual=1")

    def test_corrupt(self):
        saved=self.crash()
        saved["workspace_checkpoint"]["candidate"]["body"]["actor"]="other"
        with j.engine.begin() as db:db.execute(j.tasks.update().values(result=saved))
        self.assertEqual(w.run("key",self.b,2)["status"],"paused")
        self.assertEqual((self.root/"app.py").read_text(),"a=1\n")

    def test_numbered(self):
        t=dict(task="edit",kind="FIX",check="ok",status="active",owner="model")
        state=dict(tickets=[t])
        cp.stamp(state,self.head,1,1,"checking")
        reads=[dict(path="app.py",offset=0,text="a=1\n")]
        p=w.RangePatch(edits=[dict(path="app.py",mode="lines",first=1,last=1,replace="a=2")])
        _,diff=w.line_patch(self.root,w.numbered_reads(self.root,reads),p,False)
        cp.save(state,self.head,1,t,"model",p,reads,True,diff)
        (self.root/"app.py").write_text("a=1\n")
        saved=json.loads(json.dumps(state))
        cp.resume(saved,self.head,2)
        self.assertEqual(cp.rebuild(saved,self.root,w,False)[-1],diff)
