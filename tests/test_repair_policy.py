"""Offline recovery, candidate replay, and team changes. Model and DB mocked."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import foreman_control as fc
import repair_session as rs
import ticket_qa as tq
import qa_scope
import workspace_checkpoint as cp


class Config(SimpleNamespace):
    def model_copy(self,update):
        return Config(**dict(vars(self),**update))


class Recovery(unittest.TestCase):
    def setUp(self):
        self.b=Config(autonomy=True,manager="chief",manager_backup="",model="dev",
            alternate="dev2",third="dev3",reviewer="critic",qa_model="qa",
            diagnostician="final",prompt="Build site",context_tokens=16384)
        self.t=dict(task="Change app.js",check="app.js works",status="active",kind="FIX",owner="dev")
        self.cases=[dict(name=n,steps=[dict(action="visible",selector="#x")]) for n in ("A","B")]
        self.s=dict(log=[],workspace_head="abc",workspace_checkpoint=dict(candidate=dict(body=dict(diff="fp"))),
            qa_cases=self.cases,qa_bindings={c["name"]:self.t["task"] for c in self.cases})
        self.addCleanup(patch.stopall)
        patch.object(rs.fc.delegation,"available",side_effect=lambda b,s,models:list(filter(None,models))).start()

    def plan(self,kind="dispute",repairs=4):
        rows=[dict(name=n,status="FAIL",detail="missing",failure_kind="assertion") for n in ("A","B")]
        return rs.intent(self.b,self.s,self.t,"dev",["dev","dev2","dev3"],"failed",kind,Mock(),
                         repairs,"diff",[],{},report=dict(qa_results=rows),disputed=self.cases)

    def test_select_third_and_preserve_every_case(self):
        before=copy.deepcopy(self.s)
        action="edit_"+fc.fingerprint("dev3")[:12]
        with patch.object(fc,"choose",return_value=dict(action=action,reason="Read handlers",incident="xyz")):
            plan=self.plan()
        self.assertEqual(plan["model"],"dev3")
        self.assertEqual(rs.pending(self.s,self.t),plan)
        self.assertEqual(self.s["qa_cases"],before["qa_cases"])
        self.assertEqual(self.s["workspace_checkpoint"],before["workspace_checkpoint"])
        self.assertIn("A",plan["evidence"]["cases"])
        self.assertNotIn("invalid_browser",self.t)

    def test_source_concern_uses_existing_candidate_repair_without_test_replan(self):
        action="edit_"+fc.fingerprint("dev2")[:12]
        reason="Corroborated source concern (not measured): app.js | const seed = 0;"
        self.t["module_suite"]={"cases":[{"status":"UNVERIFIED","detail":reason}]}
        before=copy.deepcopy(self.t["module_suite"])
        with patch.object(fc,"choose",return_value=dict(action=action,reason="Inspect source",incident="xyz")) as chooser:
            plan=rs.intent(self.b,self.s,self.t,"dev",["dev","dev2"],reason,"source_contract",Mock(),3,"diff",[],{})
        packet=chooser.call_args.args[4]
        self.assertEqual(packet["machine_failure"]["kind"],"source_contract")
        self.assertIn("not a measured test failure",packet["instruction"])
        self.assertNotIn("replan",chooser.call_args.args[5])
        self.assertEqual(plan["evidence"]["failure"],reason)
        self.assertEqual(rs.pending(self.s,self.t),plan)
        self.assertEqual(self.t["module_suite"],before)

    def test_replan_disputes_without_replacing_cases(self):
        with patch.object(fc,"choose",return_value=dict(action="replan",reason="Fix selector",incident="xyz")):
            self.assertEqual(self.plan(),{"action":"qa"})
        self.assertEqual(set(self.t["invalid_browser"]),{"A","B"})
        self.assertEqual(self.s["qa_cases"],self.cases)

    def test_budget_and_no_infinite_advisory_fallback(self):
        with patch.object(fc,"choose",return_value=None) as choose:
            self.assertIsNone(self.plan(repairs=0))
            choose.assert_not_called()
            self.assertEqual([self.plan()["model"] for _ in range(6)],["dev","dev2","dev3","dev","dev2","dev3"])
            self.assertIsNone(self.plan())

    def test_ambiguous_assertions_are_routed_together(self):
        self.t["qa_comparison"]=dict(checks=[dict(name=n,transition="FAIL_TO_FAIL") for n in ("A","B")])
        self.b.model_copy=self.b.model_copy
        verdict=SimpleNamespace(checks=[SimpleNamespace(proven=False,reason="need code")]*2)
        report=dict(qa_results=[dict(status="FAIL")]*2,qa_transitions=["FAIL_TO_FAIL"]*2)
        with patch.dict(sys.modules,review_guard=SimpleNamespace(coverage=Mock(return_value=verdict))):
            with self.assertRaises(tq.DisputedTest) as ctx:
                tq.classify(self.b,self.s,self.t,self.cases,report,Mock(),True)
        self.assertEqual(ctx.exception.cases,self.cases)

    def test_elastic_not_capped_at_six_but_no_repeat(self):
        generate=Mock(return_value=json.dumps(dict(target="edit",reason="Try current source")))
        with patch.dict(sys.modules,developer=SimpleNamespace(generate=generate)):
            for i in range(fc.MAX_DECISIONS+2):
                result=fc.choose(self.b,self.s,self.t,"repair:abc",dict(machine_failure={"result":i}),
                                 {"edit":"edit candidate"},Mock(),20,elastic=True)
                self.assertIsNotNone(result)
            self.assertIsNone(fc.choose(self.b,self.s,self.t,"repair:abc",
                dict(machine_failure={"result":i}),{"edit":"edit candidate"},Mock(),20,elastic=True))

    def test_final_uncertainty_can_request_independent_review(self):
        self.s["workspace_final"]={"decision":"unsure","reason":"Missing proof"}
        key="final_"+fc.fingerprint("critic")[:12]
        with patch.object(fc,"choose",return_value=dict(action=key,reason="Check existing evidence",incident="xyz")):
            self.assertEqual(self.plan("final_uncertain"),{"action":"review"})
        self.assertEqual(self.t["final_recheck"]["model"],"critic")
        self.assertNotIn("repair_pending",self.t)
        self.assertEqual(self.s["workspace_final"]["decision"],"unsure")

    def test_done_checks_retained_during_preflight(self):
        self.s["qa_bindings"]={"A":"Accepted task","B":self.t["task"]}
        done=dict(task="Accepted task",check="proof",status="done",qa_methods=["frames"],requires_frames=True)
        unrelated=SimpleNamespace(evidence="unrelated",reason="unused")
        with patch.object(qa_scope,"evaluate",return_value=[unrelated]) as evaluate:
            qa_scope.preflight(self.b,self.s,[done,self.t],self.cases,Mock())
        self.assertEqual(self.cases,[dict(name="A",steps=[dict(action="visible",selector="#x")])])
        self.assertEqual(done["qa_methods"],["frames"])
        self.assertEqual(self.s["qa_bindings"],{"A":"Accepted task"})
        self.assertEqual(evaluate.call_args.args[2][0]["name"],"B")


class CandidateReplay(unittest.TestCase):
    def test_incremental_repair_roundtrip_and_resume(self):
        # Exercise the actual edit, line range and checkpoint code with a fake
        # storage/DB adapter and scripted model replies.
        dependencies={name:Mock() for name in
            "edit_context repo_map context_pack qa_pipeline loop_guard project_memory workspace_tasks jobs farm_workspace workspace_git developer".split()}
        dependencies["repo_map"].Index.return_value.rank.side_effect=ValueError("test map")
        store=dependencies["farm_workspace"]
        store.parts=lambda path:path.split("/")
        store.target=lambda root,path:root/path
        store.LIMIT=500000
        store.tree=lambda root:dict(entries=[dict(path=p.relative_to(root).as_posix(),directory=False)
            for p in root.rglob("*") if p.is_file()])
        d=dependencies["developer"]
        d.generate.side_effect=[json.dumps(dict(reads=[dict(path="style.css")])),
            json.dumps(dict(edits=[dict(path="app.js",mode="whole",first=0,last=0,
                                        replace="const active = true;")]))]
        spec=importlib.util.spec_from_file_location("_fix46_worker",Path(__file__).resolve().parents[1]/"workspace_build.py")
        w=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,dependencies|{"_fix46_worker":w}), tempfile.TemporaryDirectory() as tmp:
            spec.loader.exec_module(w)
            base=Path(tmp)/"base";base.mkdir()
            (base/"style.css").write_text("color: red;\n")
            (base/"app.js").write_text("const active = false;\n")
            stage=Path(tmp)/"stage";shutil.copytree(base,stage)
            t=dict(task="Change app.js",check="app.js active",kind="FIX",owner="dev",status="active")
            state=dict(workspace_head="abc",tickets=[t],log=[])
            cp.stamp(state,"abc",5,8,"Paused")
            reads=w.excerpts(stage,w.Selection(reads=[w.Read(path="style.css")]),["style.css"])
            patch1=w.Patch(edits=[w.Edit(path="style.css",search="red",replace="blue")])
            outputs,diff=w.edit_files(stage,reads,patch1,False)
            cp.save(state,"abc",1,t,"dev",patch1,reads,False,diff)
            restored=Path(tmp)/"restored";shutil.copytree(base,restored)
            _,_,_,prior,_=cp.rebuild(state,restored,w,False)
            writer=Config(model="dev3",prompt="Site",lock_html=False,context_tokens=16384)
            readset,changed,_=w.revise_candidate(restored,writer,dict(reason="Fix active",evidence={}),t,Mock(),False)
            self.assertEqual(readset[0]["path"],"app.js")
            files,diff=cp.overlay(base,restored,set(prior)|set(changed),w,False)
            t["owner"]="dev3"
            cp.save_overlay(state,"abc",1,t,"dev3",files,diff)
            saved=json.loads(json.dumps(state))
            self.assertEqual(cp.resume(saved,"abc",12),(5,8))
            replay=Path(tmp)/"replay";shutil.copytree(base,replay)
            _,_,_,replayed,actual=cp.rebuild(saved,replay,w,False)
            self.assertEqual(actual,diff)
            self.assertEqual(replayed,{"app.js":"const active = true;","style.css":"color: blue;\n"})
            self.assertEqual((base/"style.css").read_text(),"color: red;\n")
            # A second edit to an already modified file must compose against HEAD.
            (replay/"style.css").write_text("color: green;\n")
            files,diff=cp.overlay(base,replay,files,w,False)
            cp.save_overlay(state,"abc",1,t,"dev3",files,diff)
            again=Path(tmp)/"again";shutil.copytree(base,again)
            self.assertEqual(cp.rebuild(state,again,w,False)[3]["style.css"],"color: green;\n")
            self.assertEqual((again/"app.js").read_text(),"const active = true;")
            bad=Path(tmp)/"bad";shutil.copytree(base,bad)
            (bad/"app.js").write_text("changed base")
            with self.assertRaises(tq.Blocked):cp.rebuild(state,bad,w,False)

            # Resume can add both missing developer slots with the candidate intact.
            state.update(workspace="work",model="dev",alternate="",third="",completed=["accepted"])
            brief=Config(workspace="work",workspace_head="abc",repairs=12,minutes=50,
                         model="dev",alternate="dev2",third="dev3")
            brief.model_dump=lambda:dict(workspace="work",workspace_head="abc",repairs=12,minutes=50,
                                         model="dev",alternate="dev2",third="dev3")
            child=cp.fork(state,brief,"old","resume")
            self.assertEqual((child["alternate"],child["third"]),("dev2","dev3"))
            self.assertEqual(child["workspace_checkpoint"],state["workspace_checkpoint"])
            self.assertEqual(child["completed"],["accepted"])
