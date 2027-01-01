"""Generated stability checks prove the intended action and duration."""
import copy
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
import json

import farm_team
import qa_pipeline
import qa_semantics as semantics
import ticket_qa as tq
from tests.test_candidate_grounded_qa import bundle,check

def ticket():
    return dict(task="Keep the game idle until Start",check="Load the page and wait 2 seconds without clicking #start: no enemies move on the canvas, #status values stay constant, and clicking the canvas places no tower and does not change gold.",
        status="active",kind="IMPLEMENT")

def valid():
    return dict(name="[T2] Idle state",steps=[
        dict(action="wait",value="2000"),
        dict(action="unchanged_text",selector="#status"),
        dict(action="unchanged_canvas",selector="#game"),
        dict(action="click",selector="#game",x=20,y=20),
        dict(action="unchanged_text",selector="#status",before_step=4),
        dict(action="unchanged_canvas",selector="#game",before_step=4)])

def malformed():
    case=valid()
    case["steps"][0]["value"]="250"
    case["steps"][1]=dict(action="text",selector="#status",value="unchanged_text",timeout_ms=15000)
    case["steps"]=case["steps"][:-1]
    case["steps"][-1]=dict(action="text",selector="#status",value="unchanged_text")
    return case

class Semantic(unittest.TestCase):
    def test_explicit_idle_requires_sampled_time_and_post_click(self):
        t=ticket()
        self.assertEqual(semantics.suite_problem([valid()],t),"")
        self.assertIn("browser action",semantics.suite_problem([malformed()],t))
        case=valid();case["steps"][0]["value"]="250"
        self.assertIn("2000 ms",semantics.suite_problem([case],t))
        case=valid();case["steps"].pop()
        self.assertIn("repeat",semantics.suite_problem([case],t))
        case=valid();case["steps"][3]["selector"]="#other"
        self.assertIn("click",semantics.suite_problem([case],t))
        case=valid();case["steps"][1]["before_step"]=1
        self.assertEqual(semantics.suite_problem([case],t),"")
        # A real assertion timeout never replaces time spent observing.
        t2=dict(task="Show literal keyword",check="Display unchanged_text")
        self.assertEqual(semantics.case_problem(malformed(),t2),"")
        self.assertEqual(semantics.suite_problem([check("Other","#status")],
                         dict(task="Wait 2 seconds",check="Open menu")),"")

    def snapshot(self):
        t=ticket();old=malformed();done=check("[T1] Accepted","#status")
        row=dict(name=old["name"],status="FAIL",detail="text #status expected unchanged_text, observed hidden",
                 trace=[dict(step=2,action="text",status="FAIL")])
        t.update(qa_candidate_plan="old",qa_plan_attempted=True,ticket_qa=dict(results=[row]))
        ts=[dict(task="Accepted",status="done"),t]
        s=dict(log=[],qa_candidate_planning=True,qa_previous=0,qa_cases=[done,old],
            qa_bindings={done["name"]:"Accepted",old["name"]:t["task"]},
            qa_coverage=[dict(ticket=1,status="direct",cases=[dict(name=done["name"])]),
                         dict(ticket=2,status="direct",cases=[dict(name=old["name"])])],
            qa_skipped=[],qa_comparison=dict(checks=[dict(name=old["name"],before="FAIL",after="FAIL",baseline_detail=row["detail"])]),
            workspace_checkpoint=dict(candidate=dict(body=dict(diff="old"))))
        return s,ts,t,done,old

    def test_migrate_invalid_literal_failure_only(self):
        s,ts,t,done,old=self.snapshot()
        self.assertEqual(farm_team.restore_checks(s,ts),[done])
        archive=t["qa_schema_migrations"][0]
        self.assertEqual(archive["schema"],"action-as-literal")
        self.assertEqual(archive["cases"][0]["case"],old)
        self.assertEqual(archive["metadata"]["ticket_qa_results"][0]["status"],"FAIL")
        self.assertNotIn("qa_candidate_plan",t)
        self.assertNotIn("qa_plan_attempted",t)
        self.assertEqual(t["qa_gap"],"missing")
        self.assertEqual(s["qa_coverage"][0]["status"],"direct")
        self.assertEqual(t["ticket_qa"]["results"],[])
        farm_team.restore_checks(s,ts)
        self.assertEqual(len(t["qa_schema_migrations"]),1)

    def test_protect_real_failure_and_pass(self):
        for status,detail in (("PASS","passed"),("FAIL","canvas missing")):
            s,ts,t,done,old=self.snapshot()
            t["ticket_qa"]["results"][0].update(status=status,detail=detail)
            with self.assertRaises(tq.Blocked):farm_team.restore_checks(s,ts)
            self.assertEqual(s["qa_cases"],[done,old])
        for kind in ("operator","completed","inherited"):
            s,ts,t,done,old=self.snapshot()
            if kind=="operator":t["operator_qa"]="Use this literal"
            if kind=="completed":t["status"]="done"
            if kind=="inherited":s["qa_previous"]=2
            farm_team.restore_checks(s,ts)
            self.assertEqual(s["qa_cases"],[done,old])
            self.assertNotIn("qa_schema_migrations",t)

    def test_retry_preserves_invalid_evidence_until_migration(self):
        import developer as d, workspace_checkpoint as cp
        s,ts,t,done,old=self.snapshot()
        t["owner"]="dev"
        s.update(tickets=ts,workspace="w",workspace_head="base",commits=[],model="dev")
        s.pop("workspace_checkpoint")
        cp.stamp(s,"base",100,5,"test")
        brief=d.Brief(name="test",prompt="Idle state",model="dev",workspace="w",workspace_head="base",repairs=10)
        resumed=cp.fork(s,brief,"old","retry")
        migrated=resumed["tickets"][1]
        self.assertIn("ticket_qa",migrated)
        self.assertEqual(farm_team.restore_checks(resumed,resumed["tickets"]),[done])
        self.assertEqual(migrated["qa_schema_migrations"][0]["schema"],"action-as-literal")
        self.assertEqual(resumed["workspace_checkpoint"]["seconds"],0)

    def test_timed_browser_contract_cannot_be_replaced_by_module_probe(self):
        import qa_lab
        s,ts,t,done,old=self.snapshot()
        t["invalid_browser"]={old["name"]:"bad draft"}
        s["tickets"]=ts
        b=SimpleNamespace(autonomy=True)
        with patch("developer.generate",side_effect=AssertionError("Must not use model for module fallback")):
            self.assertEqual(qa_lab.run(b,s,t,s["qa_cases"],{},"index.html",[],{},Mock(),Mock(),False),[])
            self.assertEqual(tq.repair_probe(b,s,t,2,s["qa_cases"],{},[],{},Mock(),False),[])

    def test_stage_route_bad_draft_to_qa_never_developer(self):
        s,ts,t,done,old=self.snapshot()
        farm_team.restore_checks(s,ts)
        b=SimpleNamespace(workspace="w",autonomy=True,qa_model="qa",manager="pm",model="dev",prompt="Idle state",game=True)
        b.model_copy=lambda **kw:b
        files=bundle('<button id="start">Start</button><canvas id="game"></canvas><p id="status">Ready</p>')
        def reply(cfg,prompt,packet,phase):
            if phase=="qa_plan":
                self.assertIn("2000 milliseconds",prompt)
                return json.dumps(dict(cases=[malformed()]))
            return json.dumps(dict(matches=[dict(case=1,ticket=1,evidence="direct",reason="Incorrectly marked direct",observation="presence")]))
        with patch("developer.generate",side_effect=reply),patch("automatic_qa.run_browser",return_value=dict(issues=[],qa_results=[])):
            qa_pipeline.stage_plan(b,s,t,2,s["qa_cases"],files,"index.html",{},Mock())
        self.assertEqual(t["qa_gap"],"partial")
        self.assertIn("browser action",next(iter(t["invalid_browser"].values())))
        self.assertEqual(s["qa_cases"][0],done)
        # Replan still uses the real acceptance criterion and cannot return a
        # syntactically valid but under-timed or incomplete replacement.
        short=valid();short["steps"][0]["value"]="250"
        with patch("developer.generate",return_value=json.dumps(dict(cases=[short]))),patch("automatic_qa.run_browser",return_value=dict(issues=[],qa_results=[])):
            with self.assertRaisesRegex(tq.InvalidDraft,"2000 ms"):
                tq.prepare_cases(b,s,t,2,s["qa_cases"],files,"index.html",Mock())
        self.assertEqual(s["qa_cases"][0],done)
