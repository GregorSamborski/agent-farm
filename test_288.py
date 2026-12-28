import base64
from copy import deepcopy
import json
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock,patch
import qa_pipeline as p
import ticket_qa
import qa_baseline
import automatic_qa as qa

ENTRY="index.html"
BUNDLE={ENTRY:dict(data=base64.b64encode(b'<div hidden><button id="restart">Restart</button></div><canvas id="game"></canvas>').decode())}
GOALS=dict(entry=ENTRY,acceptance=[dict(ticket=1,task="Add Ice",check="Ice looks blue, distinct color")])
CASE=dict(name="[T1] Ice",steps=[dict(action="click",selector="button"),dict(action="text",selector="#status",value="Ice")])
AMBIGUOUS=dict(status="UNVERIFIED",detail="strict mode violation",trace=[dict(step=1,action="click")])
PASS=dict(status="PASS",detail="ok")
def report(*rows):
    return dict(issues=[],qa_results=list(rows),observed=[dict(tag="BUTTON",id="",text="Ice"),dict(tag="INPUT",id="query",text="private")])

class Pipeline(TestCase):
    def setUp(self):
        self.b=NS(model="m",qa_model="qa",manager="",workspace="w",prompt="Add Ice",game=False,
                  model_copy=Mock(),autonomy=False,evidence_review=False)
        self.s=dict(log=[],qa_cases=[deepcopy(CASE)],qa_previous=0)
        self.cases=self.s["qa_cases"]
        self.progress=Mock()
        self.new=deepcopy(CASE)
        self.new["steps"][0]["label"]="Ice"

    def test_planner_cache(self):
        with patch.object(qa,"run_browser",return_value=report(PASS)) as run:
            for head in ("a","a","b"):
                plan=p.plan(self.s,head,GOALS,BUNDLE,self.progress)
            self.assertEqual(run.call_count,2)
            self.assertTrue(plan["controls"][0]["hidden"])
            self.assertEqual(plan["objectives"][0]["candidate_labels"],["Ice"])
            self.assertEqual(plan["objectives"][0]["route"],"visual")
            self.assertNotIn("private",json.dumps(plan))
            self.assertNotIn("qa_results",self.s)

    def test_fallback(self):
        with patch.object(qa,"run_browser",side_effect=RuntimeError("offline")):
            plan=p.plan(self.s,"head",GOALS,BUNDLE,self.progress)
            self.assertEqual(plan["source"],"HTML only")
            self.assertFalse(plan["visible"])

    def test_empty(self):
        with patch.object(qa,"run_browser") as run:
            self.assertEqual(p.plan(self.s,"h",GOALS,{},self.progress)["source"],"no entry")
            run.assert_not_called()

    def test_generator(self):
        model=Mock(return_value=json.dumps(dict(cases=[CASE])))
        with patch.dict("sys.modules",developer=NS(generate=model)),patch.object(qa,"run_browser",return_value=report(PASS)):
            cases=p.generate(self.b,self.s,self.progress,None,GOALS,BUNDLE,"abc")
        self.assertEqual(cases,[CASE])
        self.assertEqual(model.call_count,1)
        self.assertEqual(model.call_args.args[2]["context"]["blueprint"]["source"],"browser")

    def heal(self,new):
        with patch.dict("sys.modules",developer=NS(generate=Mock(return_value=json.dumps(dict(cases=[new]))))),patch.object(qa,"run_browser",return_value=report(PASS)):
            return p.heal(self.b,self.s,self.cases,report(AMBIGUOUS),BUNDLE,ENTRY,self.progress)

    def test_ambiguity(self):
        self.assertEqual(self.heal(self.new)["qa_results"],[PASS])
        self.assertEqual(self.cases,[self.new])

    def test_cannot_weaken(self):
        self.new["steps"][-1]=dict(action="visible",selector="#status")
        self.assertEqual(self.heal(self.new)["qa_results"],[AMBIGUOUS])
        self.assertEqual(self.cases,[CASE])

    def test_saved_immutable(self):
        self.s["qa_previous"]=1
        self.heal(self.new)
        self.assertEqual(self.cases,[CASE])

    def test_broken_rerun(self):
        with patch.dict("sys.modules",developer=NS(generate=Mock(return_value=json.dumps(dict(cases=[self.new]))))),patch.object(qa,"run_browser",return_value=report()):
            with self.assertRaises(p.Blocked):
                p.heal(self.b,self.s,self.cases,report(AMBIGUOUS),BUNDLE,ENTRY,self.progress)
        self.assertEqual(self.cases,[CASE])

    def test_scoped_repair_and_baseline(self):
        saved=dict(name="Earlier",steps=[dict(action="visible",selector="#game")])
        self.cases.insert(0,saved)
        self.s.update(qa_previous=1,qa_bindings={CASE["name"]:"Ice"})
        task=dict(task="Ice")
        subset=ticket_qa.select(self.s,self.cases,task)
        base=qa_baseline.Baseline("abc",False,lambda:(ENTRY,BUNDLE),self.progress)
        gen=Mock(return_value=json.dumps(dict(cases=[self.new])))
        with patch.dict("sys.modules",developer=NS(generate=gen)),patch.object(qa,"run_browser",side_effect=[report(AMBIGUOUS),report(AMBIGUOUS),report(PASS),report(PASS)]) as run:
            _,errors=ticket_qa.stage(self.b,self.s,task,subset,BUNDLE,ENTRY,self.progress,base)
            self.assertFalse(errors)
            self.assertEqual(run.call_count,4)
            self.assertEqual(run.call_args.args[3],[self.new])
        self.assertEqual(self.s["qa_cases"],[saved,self.new])
        self.assertEqual(self.s["qa_comparison"]["checks"][0]["transition"],"PASS_TO_PASS")

    def test_timing(self):
        self.cases[0]["steps"].insert(0,dict(action="wait",value="500"))
        failed=dict(status="FAIL",trace=[dict(step=3,observed="hidden")])
        with patch.object(qa,"run_browser",return_value=report(PASS)):
            p.heal(self.b,self.s,self.cases,report(failed),BUNDLE,ENTRY,self.progress)
        self.assertEqual(self.cases[0]["steps"][2]["timeout_ms"],15000)

    def test_product_failure(self):
        failed=report(dict(status="FAIL",detail="wrong number"))
        with patch.object(qa,"run_browser") as run:
            self.assertIs(p.heal(self.b,self.s,self.cases,failed,BUNDLE,ENTRY,self.progress),failed)
            run.assert_not_called()
