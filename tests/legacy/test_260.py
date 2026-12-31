import os,unittest
import threading
from tests.legacy import test_manager as tm
from tests.legacy import test_workspace_build as w
import experiments,workspace_git
from tests.legacy import test_automatic_qa as q
from pathlib import Path
import tempfile

A=w.edit(("a.py","","a=1"))
B=w.edit(("b.py","","b=22"))
BAD=w.edit(("bad.py","","b="))

class Trials(tm.TestCase):
    setUp=w.Builds.setUp
    job=w.Builds.job
    start=w.Builds.start
    history=w.Builds.history
    def test_isolation(self):
        self.brief.update(experiment="first",alternate="backup")
        repo=workspace_git.Repo(self.root)
        main=repo.git("rev-parse","main")
        r=self.job([w.EMPTY,BAD,B])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        s=r["result"]
        self.assertEqual(s["experiments"][0]["winner"],"B")
        self.assertEqual(s["tickets"][0]["owner"],"backup")
        self.assertTrue((self.root/"b.py").exists())
        self.assertFalse((self.root/"bad.py").exists())
        self.assertEqual(main,repo.git("rev-parse","main"))
        self.assertNotIn("trial-",repo.git("branch","--list"))
        self.assertEqual(len(s["commits"]),1)
    def test_parallel(self):
        self.brief.update(experiment="first",parallel_edits=True,alternate="backup")
        barrier=threading.Barrier(2)
        def generate(b,msg,data,plan):
            if plan=="ws_read":return w.EMPTY
            barrier.wait(timeout=10)
            return A if b.model=="dev" else B
        r=self.job(generate)
        self.assertEqual(r["status"],"done",r["result"]["log"])
        rows=r["result"]["experiments"][0]["variants"]
        self.assertNotEqual(rows[0]["commit"],rows[1]["commit"])
        self.assertTrue((self.root/"a.py").exists())
        self.assertFalse((self.root/"b.py").exists())
    def test_review_blocks(self):
        self.brief.update(experiment="first",reviewer="review")
        r=self.job([w.EMPTY,A,B,tm.output(dict(winner="B",reason="More complete")),tm.review("Broken")])
        self.assertEqual(r["status"],"paused")
        self.assertEqual(r["result"]["experiments"][0]["winner"],"B")
        self.assertFalse((self.root/"b.py").exists())
        self.assertFalse(r["result"]["commits"])
    def test_both_fail(self):
        self.brief.update(experiment="first",smart_route=True)
        r=self.job([w.EMPTY,BAD,BAD])
        self.assertEqual(r["status"],"paused")
        self.assertFalse(r["result"].get("dev_attempts"))
        self.assertFalse(r["result"]["commits"])
    def test_lock(self):
        self.brief.update(experiment="first",lock_html=True)
        r=self.job([w.EMPTY,w.edit(("src/index.html","","<html>")),B])
        self.assertEqual(r["result"]["experiments"][0]["winner"],"B")
    @tm.patch.dict(os.environ, FARM_LOOP_STRATEGY="4", FARM_LOOP_UNCHANGED="4")
    def test_rescue(self):
        self.brief.update(experiment="rescue",repairs=3)
        r=self.job([w.EMPTY,ValueError("one"),w.EMPTY,ValueError("two"),w.EMPTY,ValueError("three"),w.EMPTY,A,B])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(len(r["result"]["experiments"]),1)
        self.assertEqual(r["result"]["tickets"][0]["tries"],4)
    @tm.patch.dict(os.environ, FARM_LOOP_STRATEGY="2")
    def test_rescue_after_strategy_change(self):
        self.brief.update(experiment="rescue",repairs=3)
        r=self.job([w.EMPTY,ValueError("one"),w.EMPTY,ValueError("two"),w.EMPTY,
                    *[tm.output(dict(edits=[dict(path=name+".py",mode="new",first=0,last=0,replace=name+"=1")]))
                      for name in ("a","b")]])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(len(r["result"]["experiments"]),1)
        self.assertEqual(r["result"]["tickets"][0]["tries"],3)

    def test_stop(self):
        self.brief.update(experiment="first")
        key=self.start()
        answers=iter([w.EMPTY,A,B])
        def generate(b,msg,data,plan):
            val=next(answers)
            if val==A:
                with tm.jobs.engine.begin() as db:
                    db.execute(tm.jobs.tasks.update().where(tm.jobs.c.id==key).values(error="Pause requested"))
            return val
        with tm.patch.object(tm.developer,"generate",side_effect=generate):
            tm.jobs.execute.run(key)
        self.assertFalse((self.root/"a.py").exists())
        self.assertFalse((self.root/"b.py").exists())
    def test_merge(self):
        m=dict(model="dev",requests=1,ms=200)
        s=dict(log=[],model_usage=[m.copy()])
        experiments.merge(s,dict(log=[],model_usage=[m.copy()]))
        self.assertEqual(s["model_usage"][0]["ms"],400)
    @unittest.skipUnless(os.getenv("CHROMIUM_BIN"),"Requires Chromium")
    def test_browser_winner(self):
        import renderer
        from playwright.sync_api import sync_playwright
        self.brief.update(experiment="first",automatic_qa=True,lock_html=False)
        plan=tm.output(dict(cases=[dict(name="Count check",steps=[dict(action="text",selector="#count",value="Ready")])]))
        html=lambda text:w.edit(("index.html","","<!doctype html><html><head><title>Test</title></head><body><p id='count'>"+text+"</p></body></html>"))
        with sync_playwright() as pw:
            def check(*args,**kwargs):return renderer.test_project(pw,*args,**kwargs)
            with tm.patch.object(tm.developer,"check",side_effect=check) as browser:
                r=self.job([plan,q.SCOPE,w.EMPTY,html("No"),html("Ready")])
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(browser.call_count,3)
        trial=r["result"]["experiments"][0]
        self.assertEqual(trial["winner"],"B")
        self.assertEqual(trial["variants"][0]["failed"],1)
        self.assertEqual(trial["accepted_commit"],r["result"]["commits"][0]["id"])
    def test_requests(self):
        import httpx,json
        self.brief.update(experiment="first",parallel_edits=True,alternate="backup",specialize=True)
        barrier=threading.Barrier(2)
        def post(url,json,timeout):
            if "reads" in json["format"].get("properties",{}):reply=w.EMPTY
            else:
                barrier.wait(timeout=10)
                reply=A if json["model"]=="dev" else B
            return httpx.Response(200,request=httpx.Request("POST",url),json=dict(message=dict(content=reply),done=True,eval_count=50))
        key=self.start()
        # The in-memory SQLite fixture shares one connection across threads.
        # This test measures parallel transport, not profile persistence, which
        # has its own SQLite tests. Avoid concurrent profile queries here.
        with tm.patch("httpx.post",side_effect=post),tm.patch("farm_live.connect",return_value=None), \
                tm.patch("inference_profile.profile",return_value={}), \
                tm.patch.object(tm.developer,"thinking_modes",return_value=[]):
            tm.jobs.execute.run(key)
        r=self.client.get("/tasks/"+key).json()
        self.assertEqual(r["status"],"done",r["result"]["log"])
        self.assertEqual(sum(m["output"] for m in r["result"]["model_usage"]),150)
        self.assertEqual(sum(m["calls"] for m in r["result"]["role_samples"]),3)
