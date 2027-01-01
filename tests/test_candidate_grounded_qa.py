"""New autonomous workspace checks use the actual staged candidate."""
import base64
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import automatic_qa as auto
import qa_pipeline
import ticket_qa

HTML='<button id="start-game">Start Game</button><p id="status">Ready</p>'
JS="document.getElementById('start-game').addEventListener('click', start);"


def bundle(html=HTML):
    return {path:dict(data=base64.b64encode(text.encode()).decode())
            for path,text in (("index.html",html),("game.js",JS))}


def check(name,selector):
    return dict(name=name,steps=[dict(action="visible",selector=selector)])


def ticket(task):
    return dict(task=task,check="Start Game button visible",kind="IMPLEMENT",
                directive=dict(required_changes=["Add button with id 'start-game'"]))


class GroundedQA(unittest.TestCase):
    def setUp(self):
        self.b=SimpleNamespace(workspace="w",autonomy=True,qa_model="qa",manager="pm",
                               model="dev",prompt="Show Start Game",game=True)
        self.b.model_copy=lambda **kw:self.b
        self.tickets=[ticket("Start menu"),ticket("Later ticket")]
        self.state=dict(log=[],workspace_checkpoint=dict(candidate=dict(body=dict(diff="candidate"))))
        self.old=check("Saved check","#status")
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        (root/auto.PLAN).write_text(json.dumps(dict(format="agent-farm-qa-v1",cases=[self.old])))
        self.suite=qa_pipeline.defer(self.state,root,self.tickets)

    def test_only_stage_candidate_generates_and_never_rewrites_accepted_cases(self):
        self.assertEqual(self.suite,[self.old])
        requests=[]
        def generate(cfg,prompt,packet,phase):
            requests.append(phase)
            if phase=="qa_plan":
                ctx=packet["context"]
                self.assertEqual(ctx["acceptance"][0]["ticket"],1)
                self.assertTrue(ctx["candidate_grounded"])
                self.assertIn('id="start-game"',ctx["html"])
                self.assertIn("start-game",ctx["implementation_handoff"]["source_excerpts"][0]["text"])
                self.assertEqual(ctx["blueprint"]["visible"][0]["id"],"start-game")
                self.assertEqual(packet["existing"],[self.old])
                return json.dumps(dict(cases=[check("Start Game visible","#start-game")]))
            self.assertEqual(phase,"qa_scope")
            self.assertIn("candidate_evidence",packet)
            return json.dumps(dict(matches=[dict(case=1,ticket=1,evidence="direct",reason="Start button visible",observation="presence")]))
        probe=dict(issues=[],qa_results=[dict(status="PASS")],observed=[dict(tag="button",id="start-game",text="Start Game")])
        with patch("developer.generate",side_effect=generate),patch.object(auto,"run_browser",return_value=probe):
            qa_pipeline.stage_plan(self.b,self.state,self.tickets[0],1,self.suite,bundle(),"index.html",{"game.js":JS},Mock())
            self.state["workspace_checkpoint"]["candidate"]["body"]["diff"]="edited"
            qa_pipeline.stage_plan(self.b,self.state,self.tickets[0],1,self.suite,bundle(),"index.html",{},Mock())
        self.assertEqual(requests,["qa_plan","qa_scope"])
        self.assertEqual(self.suite[0],self.old)
        self.assertEqual(self.state["qa_previous"],1)
        self.assertEqual(self.suite[1]["steps"][0]["selector"],"#start-game")
        self.assertEqual(self.state["qa_bindings"][self.suite[1]["name"]],"Start menu")
        self.assertFalse(ticket_qa.select(self.state,self.suite,self.tickets[1]))

    def test_wrong_id_is_planning_gap_not_actual_missing_required_control(self):
        t=self.tickets[0]
        self.assertIn("Unobserved selector",qa_pipeline.grounding_problem(check("Wrong","#start-game-button"),t,bundle(),"index.html",{}))
        self.assertFalse(qa_pipeline.grounding_problem(check("Required","#start-game"),t,bundle("<p>Missing</p>"),"index.html",{}))
        t=copy.deepcopy(t)
        t["directive"]={"required_changes":["Add button with id 'required-missing'"]}
        self.assertFalse(qa_pipeline.grounding_problem(check("Missing required","#required-missing"),t,bundle(),"index.html",{}))
        bad=check("Wrong visibility","#status")
        bad["steps"][0]["value"]="hidden"
        self.assertIn("Visibility assertions",qa_pipeline.grounding_problem(bad,t,bundle(),"index.html",{}))

    def test_hallucinated_control_is_marked_for_targeted_replan(self):
        plan=dict(cases=[check("Start Game visible","#start-game-button")])
        scope=dict(matches=[dict(case=1,ticket=1,evidence="direct",reason="Button",observation="presence")])
        with patch("developer.generate",side_effect=[json.dumps(plan),json.dumps(scope)]),patch.object(auto,"run_browser",return_value=dict(issues=[],qa_results=[])):
            qa_pipeline.stage_plan(self.b,self.state,self.tickets[0],1,self.suite,bundle(),"index.html",{},Mock())
        name=self.suite[-1]["name"]
        self.assertIn("#start-game-button",self.tickets[0]["invalid_browser"][name])
        self.assertEqual(self.suite[0],self.old)  # Not rewritten to make a fake PASS.
        # The existing targeted QA replanner receives the candidate handoff.
        def replan(cfg,prompt,packet,phase):
            if phase=="qa_plan":
                self.assertIn("staged_controls",packet)
                self.assertIn("#start-game-button",str(packet["invalid"]))
                return json.dumps(dict(cases=[check(name,"#start-game")]))
            return json.dumps(scope)
        with patch("developer.generate",side_effect=replan),patch.object(ticket_qa,"route_evidence",return_value="browser"),patch.object(auto,"run_browser",return_value=dict(issues=[],qa_results=[])):
            scoped=ticket_qa.prepare_cases(self.b,self.state,self.tickets[0],1,self.suite,bundle(),"index.html",Mock())
        self.assertEqual(scoped[0]["steps"][0]["selector"],"#start-game")
        self.assertNotIn("invalid_browser",self.tickets[0])
        self.assertEqual(self.suite[0],self.old)


class WorkerOrder(unittest.TestCase):
    def test_developer_runs_before_new_qa_and_candidate_commits_only_after_browser(self):
        from tests.legacy import test_workspace_build as wb
        from tests.legacy import test_manager as tm
        wb.Builds.setUp(self)
        self.start=lambda:wb.Builds.start(self)
        self.brief.update(prompt="Add Start Game button",automatic_qa=True,lock_html=False,
                          autonomy=True,qa_model="review",repairs=0)
        old='<p id="status">Ready</p>'
        revised=old+'<button id="start-game">Start Game</button>'
        self.client.put(self.url+"/file",json=dict(path="index.html",content=old)).raise_for_status()
        self.client.post(self.url+"/git",json=dict(action="commit",message="base",version=wb.Builds.history(self)["version"])).raise_for_status()
        events=[]
        def answer(b,instruction,data,plan):
            events.append(plan)
            if plan=="ws_read":
                self.assertEqual(data["acceptance_tests"],[])
                return wb.read("index.html")
            if plan=="ws_edit":return wb.edit(("index.html",old,revised))
            if plan=="qa_plan":
                self.assertIn('id="start-game"',data["context"]["html"])
                self.assertEqual((self.root/"index.html").read_text(),old)
                return tm.output(dict(cases=[check("Start button visible","#start-game")]))
            if plan=="qa_scope":
                self.assertIn("candidate_evidence",data)
                return tm.output(dict(matches=[dict(case=1,ticket=1,evidence="direct",reason="Start visible",observation="presence")]))
            self.fail("Unexpected model stage: "+str(plan))
        def browser(files,game,entry=None,cases=None):
            html=base64.b64decode(files[entry]["data"]).decode()
            return dict(issues=[],qa_results=[dict(status="PASS" if "#start-game" not in str(c) or 'id="start-game"' in html else "FAIL",detail="Browser observation") for c in cases or []])
        with patch.object(tm.developer,"check",side_effect=browser):
            result=wb.Builds.job(self,answer)["result"]
        self.assertTrue(result["passed"],result["log"])
        self.assertLess(events.index("ws_edit"),events.index("qa_plan"))
        self.assertEqual(len(result["commits"]),1)
        self.assertEqual((self.root/"index.html").read_text(),revised)
