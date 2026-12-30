from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
import adaptive,evolution
import json

parts=tm.output(dict(parts=[dict(task="Create module",check="Module exists"),dict(task="Connect module",check="Module imported")]))
edits=[w.EMPTY,w.edit(("lib.py","","x=1")),w.EMPTY,w.edit(("main.py","","import lib"))]
class Experience(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    def test_split(self):
        self.brief.update(prompt="Build a.py b.py c.py d.py",auto_split=True,specialize=True)
        r=self.job([parts]+edits)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        s=r["result"]
        self.assertEqual(len(s["commits"]),2)
        self.assertIn(self.brief["prompt"],s["tickets"][-1]["check"])
        self.assertEqual(s["skill_tables"]["Coding"][0]["wins"],2)
    def test_recover(self):
        self.brief.update(auto_split=True,repairs=1)
        r=self.job([w.EMPTY,ValueError("Output truncated. Simplify the implementation."),parts]+edits)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(len(r["result"]["commits"]),2)
    def test_order(self):
        self.brief.update(auto_split=True,prompt="1. Build a.py b.py c.py d.py\n2. Add test module")
        r=self.job(edits)
        self.assertEqual(r["status"],"done")
        self.assertNotIn("splits",r["result"])
    def test_invalid(self):
        self.brief.update(auto_split=True,prompt="Build a.py b.py c.py d.py")
        r=self.job([parts.replace("Create module","[TEST] Check module")]+edits[:2])
        self.assertEqual(r["status"],"done")
        self.assertNotIn("splits",r["result"])
    def test_rank(self):
        rows=[dict(skill=k,model=m,ok=(m=="dev")== (k=="Coding"),seconds=30) for k in ["Coding","Debugging"] for m in ["dev","alt"]]*4
        for k,m in [("Coding","dev"),("Debugging","alt")]:
            self.assertEqual(adaptive.choose(dict(specialize=True,specialty=k),["dev","alt"],rows,{},set()),m)
    def test_history(self):
        s={}
        evolution.collect(s,"dev","review",2,123,True)
        s["repair_patterns"]={"size":1,"private text":1}
        with tm.jobs.engine.begin() as db:
            db.execute(tm.jobs.tasks.insert().values(id="old",agent="developer",text="{}",status="done",result=s,due=0,attempts=1,created=0))
        data,tips=evolution.history("current",["dev"])
        self.assertEqual(tips,{"size":1})
        self.assertEqual(data[0]["tokens"],123)
        self.assertEqual(data[0]["ms"],2000)
    def test_role_tracking(self):
        d=tm.developer
        b=d.Brief(**self.brief,specialize=True)
        s={}
        tok=d.call_state.set(s)
        try:
            with tm.patch.object(d,"_generate",side_effect=[tm.review(),"{}"]):
                for i in range(2):d.generate(b,"test",{},"review")
        finally:d.call_state.reset(tok)
        self.assertEqual(s["role_samples"][0]["valid"],1)
        self.assertEqual(s["role_samples"][0]["calls"],2)
