import time
from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
import adaptive as a, farm_stats as f

def sample(m,ok,s,tps):
    return dict(model=m,ok=ok,first=True,seconds=s,step=1,tokens=2000,measured=tps,eval_ns=10**9,thinking="high",skill="Coding")

class Metrics(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start

    def test_routing(self):
        rows=[sample("fast",i==0,20,110) for i in range(10)]+[sample("steady",True,105,24) for i in range(10)]
        self.assertEqual(a.choose({},["fast","steady"],rows,{},set()),"steady")
        self.assertEqual(a.rank(["new"],[],{})[0]["score"],40)
        self.assertEqual(a.rank(["fast"],[sample("fast",False,1,200)],{})[0]["score"],a.rank(["fast"],[sample("fast",False,500,1)],{})[0]["score"])
        self.assertEqual(a.choose({},["fast","steady"],rows,{},{"steady"}),"fast")

    def test_explore(self):
        state=dict(dev_board=[dict(model="high",tries=30),dict(model="low",tries=2)],explore=True,log=[])
        with tm.patch("random.random",return_value=.91):
            self.assertEqual(a.explore(state,set(),"high"),"low")
        with tm.patch("random.random",return_value=.98),tm.patch("random.choice",side_effect=lambda xs:xs[-1]):
            self.assertEqual(a.explore(state,set(),"high"),"low")
        with tm.patch("random.random",return_value=.55):
            self.assertEqual(a.explore(state,set(),"high"),"high")

    def test_archive(self):
        j=tm.jobs
        key=j.submit("developer","private")
        r=dict(workspace="example",model="dev",prompt="private",dev_attempts=[sample("dev",False,30,110),sample("dev",True,100,30)],
               empty_writes={"dev":2},experiments=[dict(winner="B",accepted_commit="123",variants=[dict(slot="B",model="dev",diff="private")])])
        with j.engine.begin() as db:
            db.execute(j.tasks.update().where(j.c.id==key).values(created=int(time.time())-9*86400,status="paused",result=r))
        for _ in range(2):f.backfill(j.engine)
        with j.engine.begin() as db:db.execute(j.tasks.delete().where(j.c.id==key))
        self.assertNotIn("private",str(f.runs(j.engine)))
        self.assertEqual(self.client.get("/statistics/data?days=7").json()["count"],0)
        data=self.client.get("/statistics/data?days=30").json()
        self.assertEqual(data["count"],1)
        self.assertEqual(len(data["suspensions"]),1)
        x=data["board"][0]
        self.assertEqual((x["tokens"],x["wasted"],x["delivery"],x["merged"]),(4000,30,130,1))
        self.assertEqual(self.client.get("/statistics/data?days=-1").status_code,422)
        self.assertIn("Developer ranking",self.client.get("/statistics").text)
        self.assertEqual(len(a.history(key,["dev"])[0]),0)

    def test_save(self):
        r=self.job([w.EMPTY,w.edit(("lib.py","","x=1"))])
        self.assertEqual(r["status"],"done")
        x=self.client.get("/statistics/data").json()
        self.assertEqual(x["board"][0]["wins"],1)
        self.assertEqual(x["split"][0]["value"],"Python")

    def test_decay(self):
        d=f.snapshot(dict(model="dev",dev_attempts=[sample("dev",True,120,40)]))
        rows,_=f.samples([("old",time.time()-30*86400,d)])
        self.assertAlmostEqual(rows[0]["weight"],.5,places=4)
