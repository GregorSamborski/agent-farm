import os
os.environ["TEST_DB"]="sqlite://"
import json
from unittest import TestCase
from unittest.mock import patch
from contextlib import ExitStack
from fastapi.testclient import TestClient
import api, developer, jobs

def output(x):
    return json.dumps(x)
def ticket(task,owner="primary"):
    return dict(task=task,owner=owner,check="Check "+task)
def plan(*tasks):
    return output(dict(tickets=list(tasks)))
def decision(action):
    return output(dict(action=action,reason="manager "+action))
def edit(x,y):
    return output(dict(edits=[dict(file="app.js",search=str(x),replace=str(y))]))
def review(*errors):
    return output(dict(summary="review",defects=list(errors)))
FILES=output(dict(body="<main>Counter</main>",js="let x=0;",css="body{}"))
OK=dict(issues=[])
BAD=dict(issues=["broken"])

class Team(TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        db=jobs.s.create_engine("sqlite://",poolclass=jobs.s.pool.StaticPool,connect_args={"check_same_thread":False})
        for module in (jobs,api):
            stack.enter_context(patch.object(module,"engine",db))
        stack.enter_context(patch("cockpit.installed_models",return_value=["dev","backup","boss","review"]))
        self.client=stack.enter_context(TestClient(api.app))
        self.brief=dict(name="Example",prompt="Build counter",model="dev",manager="boss",alternate="backup",repairs=3)
    def run_job(self,answers,checks):
        c=self.client
        key=c.post("/projects",json=self.brief).json()["id"]
        with patch.object(developer,"generate",side_effect=answers) as gen,patch.object(developer,"check",side_effect=checks):
            jobs.execute.run(key)
        response=c.get("/tasks/"+key).json()
        self.assertEqual(len(answers),gen.call_count,response.get("error"))
        for call in gen.call_args_list:
            self.assertEqual(call.args[0].model=="boss",len(call.args)>3 and call.args[3] in ("assign","assess"))
        return key,response["result"],response["status"]
    def test_queue(self):
        self.brief.update(prompt="1. Base\n2. Increment",reviewer="review")
        key,r,status=self.run_job([plan(ticket("Increment","alternate"),ticket("Base")),FILES,review(),decision("accept"),edit(0,1),review(),decision("accept")],[OK,OK])
        self.assertEqual(status,"done")
        self.assertEqual(r["completed"],["Base","Increment"])
        self.assertEqual(r["memory"][1]["owner"],"backup")
        self.assertEqual(developer.get(key)["app.js"],"let x=1;")
    def test_handoff(self):
        self.brief.update(reviewer="review")
        _,r,status=self.run_job([plan(ticket("Base")),FILES,review("bad"),decision("accept"),edit(0,1),review("wrong"),decision("handoff"),edit(1,2),review(),decision("accept")],[OK]*3)
        self.assertEqual(status,"done")
        self.assertEqual([x["model"] for x in r["events"] if x["event"]=="attempt"],["dev","dev","backup"])
    def test_after_failures(self):
        _,r,status=self.run_job([plan(ticket("Base")),"{}","{}",decision("handoff"),FILES,decision("accept")],[OK])
        self.assertEqual(status,"done")
        self.assertEqual(r["memory"][0]["owner"],"backup")
    def test_pause_resume(self):
        key,r,status=self.run_job([plan(ticket("Base"),ticket("Inc")),FILES,decision("accept"),edit(0,1),decision("pause")],[OK,OK])
        self.assertEqual(status,"paused")
        self.assertEqual(developer.get(key)["app.js"],"let x=0;")
        self.brief.update(parent=key)
        _,r,status=self.run_job([edit(0,1),decision("accept")],[OK,OK])
        self.assertEqual(status,"done")
        self.assertEqual(r["completed"],["Base","Inc"])
        self.assertEqual(len(r["memory"]),2)
    def test_failed_checks(self):
        self.brief.update(repairs=1)
        _,r,status=self.run_job([plan(ticket("Base")),FILES,edit(0,1)],[BAD,BAD])
        self.assertEqual(status,"failed")
        self.assertFalse(r["passed"])
        self.assertEqual(r["memory"],[])
    def test_unavailable(self):
        self.brief.update(manager="unknown")
        self.assertEqual(self.client.post("/projects",json=self.brief).status_code,422)
