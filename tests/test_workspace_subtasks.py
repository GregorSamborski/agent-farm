import copy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import evolution
import qa_lab
import qa_pipeline
import ticket_qa
import workspace_subtasks as sub


def part(task,check):return evolution.Part(task=task,check=check)


class Subtasks(unittest.TestCase):
    def setUp(self):
        self.old=dict(task="Types",check="Ratios",status="done",commit="a",kind="IMPLEMENT")
        self.t=dict(task="Progressive enemies: - Preserve wave 1. - Runner from 2. - Tank from 3. - Elite from 6. - Boss every fifth wave.",
                    check="Deterministic seeded spawn simulation for waves 1..10",kind="IMPLEMENT",status="active",owner="local",total_tries=4)
        self.later=dict(task="Health",check="Growth",kind="IMPLEMENT",status="pending")
        self.tickets=[self.old,self.t,self.later]
        self.proxy=dict(name="[T2] Wave",steps=[dict(action="click"),dict(action="text",value="Wave: 1"),dict(action="advance",value="180000",until_loss=True),dict(action="exact_text",value="Wave: 2")])
        self.saved=copy.deepcopy(self.proxy);self.saved["name"]="Saved regression"
        self.peer=dict(name="[T2] Real check",steps=[dict(action="text",value="Runner")])
        self.future=dict(name="[T3] Health",steps=[])
        self.suite=[self.saved,self.proxy,self.peer,self.future]
        self.s=dict(tickets=self.tickets,qa_candidate_planning=True,qa_previous=1,qa_cases=self.suite,workspace_head="a",log=[],qa_bindings={self.proxy['name']:self.t['task'],self.peer['name']:self.t['task'],self.future['name']:self.later['task']},qa_coverage=[dict(ticket=i,status="missing",cases=[]) for i in range(1,4)])
        self.parts=[part("Add runners","Verify start boundary"),part("Add tanks","Verify tank boundary"),part("Add elites and bosses","Verify remaining boundaries")]
        self.b=SimpleNamespace(auto_split=True,autonomy=True,automatic_qa=True,cards=[])
    def test_scoped_plan_and_commit_context(self):
        self.assertTrue(sub.eligible(self.b,self.s,self.tickets,self.t))
        self.assertTrue(sub.install(self.s,self.tickets,2,self.parts,self.suite))
        self.assertIs(self.tickets[0],self.old);self.assertIs(self.tickets[-1],self.later)
        first,second,final=self.tickets[1:4]
        self.assertIn(self.t['check'],final['check']);self.assertNotIn(self.t['check'],first['check'])
        self.assertEqual(self.suite,[self.saved,self.peer,self.future]);self.assertEqual(self.s['qa_bindings'][self.peer['name']],final['task'])
        self.assertEqual(self.s['qa_bindings'][self.future['name']],self.later['task'])
        self.assertEqual(self.s['subdivision_history'][0]['retired_drafts'],[self.proxy])
        first.update(status="done",commit="b",paths=["game.js"])
        self.assertEqual(sub.context(self.s,second)[0]['commit'],"b")
        self.assertEqual([x['task'] for x in sub.siblings(self.s,final)],[first['task']])
        self.assertEqual([x['ticket'] for x in self.s['qa_coverage']],list(range(1,6)))
        self.assertFalse(sub.eligible(self.b,self.s,self.tickets,second))
        persisted=json.loads(json.dumps(self.s))
        self.assertEqual(sub.context(persisted,persisted['tickets'][2])[0]['commit'],"b")
    def test_protections(self):
        for field in ('operator_qa','directive','module_test','visual_goal','requires_frames','runtime_contract','split_parent'):
            self.assertFalse(sub.eligible(self.b,self.s,self.tickets,dict(self.t,**{field:True})))
        self.s['workspace_checkpoint']={'candidate':{'body':{}}}
        self.assertFalse(sub.eligible(self.b,self.s,self.tickets,self.t))
        self.s.pop('workspace_checkpoint');self.b.cards=[{}]
        self.assertFalse(sub.eligible(self.b,self.s,self.tickets,self.t))
    def test_protected_pass_and_invalid_plan(self):
        self.t['qa_comparison']={'checks':[dict(name=self.proxy['name'],before='PASS',after='FAIL')]}
        self.assertFalse(sub.install(self.s,self.tickets,2,[self.parts[0],self.parts[0]],self.suite))
        self.assertEqual(self.tickets,[self.old,self.t,self.later])
        self.assertTrue(sub.install(self.s,self.tickets,2,self.parts,self.suite))
        self.assertIn(self.proxy,self.suite)
    def test_no_browser_proxy_for_simulation(self):
        self.s['qa_bindings']={}
        self.assertTrue(qa_lab.module_goal(self.s,self.t,[]))
        self.assertFalse(qa_lab.module_goal(self.s,dict(self.t,check='Deterministic browser simulation'),[]))
        with patch.object(qa_pipeline,'plan',side_effect=AssertionError('Must not plan a browser proxy')):
            qa_pipeline.stage_plan(self.b,self.s,self.t,2,[],{},'index.html',{},Mock())
    def test_planner_called_once_per_phase_and_queue_advances(self):
        self.b.manager="manager";self.b.architect="";self.b.model="local";self.b.prompt="Eight ordered tasks"
        self.b.model_copy=lambda update:self.b
        self.t['total_tries']=0
        generator=Mock(side_effect=['{"parts":[]}',json.dumps(dict(parts=[p.model_dump() for p in self.parts]))])
        with patch.dict('sys.modules',developer=SimpleNamespace(generate=generator)),patch('delegation.available',return_value=['manager']):
            self.assertFalse(sub.split(self.b,self.s,self.tickets,2,self.suite,Mock()))
            self.assertFalse(sub.split(self.b,self.s,self.tickets,2,self.suite,Mock()))
            self.t['total_tries']=2
            self.assertTrue(sub.split(self.b,self.s,self.tickets,2,self.suite,Mock()))
        self.assertEqual(generator.call_count,2)
        self.assertEqual([x['task'] for _,x in evolution.queue(self.tickets)][1:4],[p.task for p in self.parts])

    def test_simulation_measurement_and_sibling_regression(self):
        self.assertTrue(sub.install(self.s,self.tickets,2,self.parts,self.suite))
        first,current=self.tickets[1:3];first['status']='done'
        self.s['workspace_checkpoint']={'candidate':{'body':{'diff':'new'}}}
        observation=lambda n:dict(count=dict(actual=n,expected=2))
        first['module_test']=dict(body='return rows',expected=dict(count=2),evidence=dict(status='PASS',task=first['task']))
        b=Mock(autonomy=True,qa_model='qa',reviewer='critic',model='local',diagnostician='',alternate='',third='')
        replies=['{"method":"javascript","body":"return rows","purpose":"Verify tank boundary"}',
                 '{"decision":"approve","reason":"Valid test contract"}',
                 '{"decision":"complete","reason":"Measured real simulation"}']
        with patch.dict('sys.modules',developer=SimpleNamespace(generate=Mock(side_effect=replies))),patch('delegation.available',return_value=['qa','critic']),patch('delegation.local',return_value=True),patch('qa_lab.sample',side_effect=[observation(2),observation(1),observation(2)]) as sample:
            evidence=qa_lab.run_single(b,self.s,current,self.suite,{'game.js':{'data':''}},'index.html',[],{},lambda:('index.html',{}),Mock(),False)
            self.assertEqual(sample.call_count,3)
        self.assertEqual([r['status'] for r in evidence],['PASS','PASS']);self.assertIn('module_test',current)

    def test_source_error_only_if_new_source_exception_repeated(self):
        row=dict(status='UNVERIFIED',detail='Clock.run_for: ReferenceError: ENEMY_TYPES is not defined\n at Game.spawnEnemy (https://preview.invalid/src/game.js:205:21)')
        report=dict(qa_results=[row,row]); cases=[self.proxy,self.peer]
        prior=([],[dict(status='FAIL'),dict(status='PASS')])
        self.assertIn('ENEMY_TYPES',ticket_qa.candidate_runtime_error(self.t,cases,report,prior,{'src/game.js':{}}))
        self.assertEqual('',ticket_qa.candidate_runtime_error(self.t,cases,report,prior,{}))
        self.assertEqual('',ticket_qa.candidate_runtime_error(self.t,cases,report,([], [dict(status='UNVERIFIED')]*2),{'src/game.js':{}}))
    def test_prior_browser_check_cannot_be_ignored(self):
        self.assertTrue(sub.install(self.s,self.tickets,2,self.parts,self.suite))
        first,second=self.tickets[1:3];first['status']='done'
        self.s['qa_bindings'][self.peer['name']]=first['task'];self.b.game=True
        with patch('automatic_qa.run_browser',return_value={'qa_results':[dict(name=self.peer['name'],status='FAIL')]}):
            with self.assertRaisesRegex(ValueError,'Earlier subtask regression'):sub.browser_regressions(self.b,self.s,second,self.suite,{},'index.html',Mock())

if __name__=='__main__':unittest.main()
