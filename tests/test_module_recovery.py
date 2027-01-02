"""Bounded QA author handoff with independent audit and retained candidate."""
import copy
import json
from types import SimpleNamespace
import unittest
import httpx
from unittest.mock import Mock,patch

import qa_lab
from candidate_validation import InvalidJavaScript


def program(body):return json.dumps(dict(method='javascript',body=body,purpose='Verify runtime behavior'))
def observation(n):return dict(count=dict(actual=n,expected=2))


class Config(SimpleNamespace):
    def model_copy(self,update):return Config(**(vars(self)|update))


class ModuleRecovery(unittest.TestCase):
    def setUp(self):
        self.t=dict(task='Add a second variant',check='Deterministic seeded simulation of variants',owner='dev',status='active')
        self.s=dict(qa_candidate_planning=True,log=[],tickets=[self.t],qa_cases=[],qa_bindings={},workspace_head='head',
                    workspace_checkpoint=dict(candidate=dict(body=dict(diff='diff',actor='dev'))))
        self.b=Config(autonomy=True,qa_model='qa',reviewer='critic',diagnostician='other',alternate='',model='dev',third='',rescue_pool='local')
        self.bundle={'game.js':{'data':''}}
        self.checkpoint=copy.deepcopy(self.s['workspace_checkpoint'])
        self.calls=[]
        self.draft_reviews=[]
    def run_qa(self,answers,observations):
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_test_review":
                self.draft_reviews.append((cfg.model,copy.deepcopy(packet)))
                return '{"decision":"approve","reason":"Valid test contract for fixture"}'
            self.calls.append((cfg.model,phase,copy.deepcopy(packet),cfg.rescue_pool))
            return next(answers)
        with patch.dict('sys.modules',developer=SimpleNamespace(generate=generate)),patch('delegation.available',side_effect=lambda b,s,models:[m for m in models if m]),patch('delegation.local',return_value=True),patch('qa_lab.sample',side_effect=observations) as sample:
            evidence=qa_lab.run_single(self.b,self.s,self.t,[],self.bundle,'index.html',[],{},lambda:('index.html',{}),Mock(),False)
            self.assertEqual(self.s['workspace_checkpoint'],self.checkpoint)
            return evidence,sample.call_count
    def test_exact_repeat_handoff_and_independence(self):
        invalid='if (false) return [];'
        valid='const rows=[]; return rows;'
        result,calls=self.run_qa(iter([program(invalid),program(invalid),program(valid),'{"decision":"complete","reason":"Measured real code"}']),
            [ValueError('Module error: Error: measure() must return observations'),observation(1),observation(2)])
        self.assertEqual(calls,3) # repeat is rejected before running
        self.assertEqual([x[:2] for x in self.calls],[('qa','qa_program'),('qa','qa_program'),('critic','qa_program'),('qa','qa_audit')])
        self.assertTrue(all(x[3]=='team' for x in self.calls))
        self.assertEqual(self.calls[2][2]['rejected_test']['body'],invalid)
        self.assertIn('Same rejected test',self.calls[2][2]['correction'])
        self.assertIn('measure() must return observations',self.calls[2][2]['correction'])
        self.assertEqual(result[0]['planner'],'critic')
        self.assertEqual(result[0]['reviewer'],'qa')
    def test_legacy_resume_switches_before_regenerating(self):
        reason='Baseline module probe: Module error: Error: measure() must return observations'
        self.t['lab_inconclusive']=reason
        self.s['manual_history']=[dict(mode='resume',previous_reason='QA · Explicit JS check inconclusive: '+reason)]
        result,_=self.run_qa(iter([program('return [];'),'{"decision":"complete","reason":"Measured correct values"}']),[observation(1),observation(2)])
        self.assertEqual(self.calls[0][0],'critic')
        self.assertEqual(self.calls[0][2]['correction'],reason)
        self.assertEqual(result[0]['status'],'PASS')
    def test_syntax_preflight_and_bounded_attempts(self):
        result,calls=self.run_qa(iter([program('const ='),program('const ='),program('return ('),program('return (')]),[])
        self.assertEqual(result,[]);self.assertEqual(calls,0)
        self.assertEqual(len(self.calls),4)
        self.assertNotIn('module_test',self.t)
        self.assertEqual(len(self.t['lab_history']['attempts']),4)
        with self.assertRaises(InvalidJavaScript):qa_lab.validate_program('const foo = ;')
        qa_lab.validate_program('const rows = []; return rows;')
        with self.assertRaisesRegex(ValueError,'explicitly return'):qa_lab.validate_program('const rows = [];')
    def test_confirmed_defect_is_not_rerolled(self):
        with self.assertRaisesRegex(qa_lab.ProductFailure,'Confirmed module failure'):
            self.run_qa(iter([program('return [];'),'{"decision":"defect","reason":"Actual behavior differs"}']),[observation(1),observation(1)])
        self.assertEqual(len(self.calls),2)
        self.assertNotIn('module_test',self.t)
        self.assertEqual(self.s['workspace_checkpoint'],self.checkpoint)
    def test_no_independent_reviewer_no_measurement(self):
        self.b.reviewer=self.b.diagnostician=''
        self.b.model='qa';self.t['owner']='qa';self.s['workspace_checkpoint']['candidate']['body']['actor']='qa';self.checkpoint=copy.deepcopy(self.s['workspace_checkpoint'])
        result,calls=self.run_qa(iter([]),[])
        self.assertEqual(result,[]);self.assertEqual(calls,0)
        self.assertEqual(self.t['lab_inconclusive'],'No independent local reviewer')
    def test_history_is_candidate_scoped(self):
        history=qa_lab.history_for(self.t,'a');qa_lab.reject(history,'qa','baseline','error','return 1;',True)
        self.assertTrue(qa_lab.rejected_before(history,'return 1;'))
        self.assertFalse(qa_lab.rejected_before(qa_lab.history_for(self.t,'b'),'return 1;'))
    def test_infrastructure_resumes_same_approved_program(self):
        body='return [];'
        result,calls=self.run_qa(iter([program(body)]),[RuntimeError('renderer unavailable')])
        self.assertEqual(calls,1);self.assertEqual(result,[])
        self.assertEqual(self.t["module_queue"]["tests"][-1]["status"],"UNVERIFIED")
        self.t.pop("lab_tried",None) # farm_team.prepare_checks clears this on pause
        result,calls=self.run_qa(iter(['{"decision":"complete","reason":"Measured actual behavior"}']),[observation(1),observation(2)])
        self.assertEqual(calls,2);self.assertEqual(result[0]['status'],'PASS')
        self.assertEqual(len(self.draft_reviews),1)
        self.assertEqual([x[1] for x in self.calls],["qa_program","qa_audit"])

    def test_audit_gap_repairs_measured_body_and_remeasures(self):
        base="const seed = 0; const rows=[]; return rows;"
        patch_reply=json.dumps(dict(edits=[dict(old="seed = 0",new="seed = 17")],purpose="Add fixed seed"))
        result,calls=self.run_qa(iter([program(base),'{"decision":"incomplete","reason":"Set the fixed seed"}',
            patch_reply,'{"decision":"complete","reason":"Seeded real measurements"}']),[observation(1),observation(2)]*2)
        self.assertEqual(calls,4)
        self.assertEqual(self.calls[2][2]["repair_test"]["body"],base)
        self.assertIn("fixed seed",self.calls[2][2]["repair_test"]["error"])
        self.assertEqual(self.t["module_test"]["body"],base.replace("seed = 0","seed = 17"))
        self.assertEqual(result[0]["status"],"PASS")

    def test_legacy_measured_draft_survives_invalid_repairs(self):
        base="const seed = 0; const rows=[]; return rows;"
        history=qa_lab.history_for(self.t,"module63:diff:head")
        qa_lab.reject(history,"qa","audit","Missing seed",base,True)
        qa_lab.reject(history,"other","planning","Truncated reply","",False)
        bad=json.dumps(dict(edits=[dict(old="not there",new="seed = 5")],purpose="Fix seed"))
        good=json.dumps(dict(edits=[dict(old="seed = 0",new="seed = 17")],purpose="Fix seed"))
        result,calls=self.run_qa(iter([bad,good,'{"decision":"complete","reason":"Seeded real measurements"}']),[observation(1),observation(2)])
        self.assertEqual(calls,2)
        self.assertEqual(self.calls[0][2]["repair_test"]["body"],base)
        self.assertEqual(self.calls[1][2]["repair_test"]["body"],base)
        self.assertEqual(result[0]["status"],"PASS")
        self.assertEqual(self.t["lab_history"]["repair_base"]["body"],base)

    def test_exact_snippet_edits(self):
        base="const a=1; const b=2; return a+b;"
        E=qa_lab.TestEdit
        self.assertEqual(qa_lab.apply_test_edits(base,[E(old="a=1",new="a=3")]),base.replace("a=1","a=3"))
        for old,new in [(base,"return [];"),("const","let"),("absent","x"),("a=1","a=1")]:
            with self.assertRaises(ValueError):qa_lab.apply_test_edits(base,[E(old=old,new=new)])

    def test_truncation_and_timeout_rotate_immediately(self):
        for error in [ValueError("Output truncated. Return a smaller module test"),httpx.ReadTimeout("deadline")]:
            with self.subTest(error=error):
                self.setUp()
                def generate(cfg,prompt,packet,phase):
                    if phase=="qa_test_review":return '{"decision":"approve","reason":"Valid contract"}'
                    self.calls.append((cfg.model,phase))
                    if len(self.calls)==1:raise error
                    return program("return [];") if phase=="qa_program" else '{"decision":"complete","reason":"Measured real behavior"}'
                with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,models:[m for m in models if m]),patch("delegation.local",return_value=True),patch("qa_lab.sample",side_effect=[observation(1),observation(2)]):
                    proof=qa_lab.run_single(self.b,self.s,self.t,[],self.bundle,"index.html",[],{},lambda:("index.html",{}),Mock(),False)
                self.assertEqual([x[0] for x in self.calls[:2]],["qa","critic"])
                self.assertEqual(proof[0]["status"],"PASS")

    def test_quality_ranking_and_resume_rotation(self):
        s=dict(tickets=[dict(module_test=dict(evidence=dict(status="PASS",planner="good"))),
                        dict(lab_history=dict(attempts=[dict(planner="bad",phase="preflight"),
                            dict(planner="measured",phase="audit")]))])
        scores=qa_lab.author_scores(s)
        local=["bad","unknown","good","measured"]
        self.assertEqual(qa_lab.author_order(local,"dev",[],None,None,scores),["good","measured","unknown","bad"])
        self.assertEqual(qa_lab.author_order(local,"dev",[dict(planner="good")],None,None,scores)[0],"measured")

if __name__=='__main__':unittest.main()
