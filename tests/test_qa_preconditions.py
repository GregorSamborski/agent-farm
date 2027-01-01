"""Offline regression for fresh-page setup and bounded recovery."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import qa_baseline
import ticket_qa as qa


class SetupRecovery(unittest.TestCase):
    def setUp(self):
        hidden=dict(action="hidden",selector="#overlay")
        visible=dict(action="visible",selector="#overlay")
        click=dict(action="click",selector="#restart")
        self.cases=[
            dict(name="Initial state",steps=[hidden]),
            dict(name="Restart",steps=[hidden,dict(action="advance",value="600000"),visible,click,hidden]),
            dict(name="Status after restart",steps=[visible,click,dict(action="changed_text",selector="#status")]),
        ]
        self.failure="visible #overlay expected visible, observed hidden"
        self.rows=[dict(status="PASS"),dict(status="PASS"),
                   dict(status="FAIL",detail=self.failure,failure_kind="assertion",
                        trace=[dict(step=1,status="FAIL",action="visible",selector="#overlay",
                                    observed="hidden",matched=1)])]
        self.report=dict(qa_results=self.rows,qa_transitions=["PASS_TO_PASS","PASS_TO_PASS","FAIL_TO_FAIL"])
        self.t=dict(task="Restart",check="Initial overlay hidden and restart works",
                    reproductions=[dict(name=self.cases[2]["name"],confirmed=True,first=self.failure,second=self.failure)],
                    qa_comparison=dict(head="head",suite=qa_baseline.fingerprint(self.cases),checks=[
                        dict(name=c["name"],transition=r,before=r.split("_TO_")[0])
                        for c,r in zip(self.cases,self.report["qa_transitions"])]))
        self.state=dict(log=[],workspace_head="head",qa_cases=self.cases,
                        qa_bindings={c["name"]:"Restart" for c in self.cases},
                        workspace_checkpoint=dict(candidate=dict(body=dict(diff="candidate"))))
        self.b=SimpleNamespace(autonomy=True,manager="manager",qa_model="qa",prompt="Restart the game")
        self.b.model_copy=lambda **kw:self.b
        self.verdict=SimpleNamespace(checks=[SimpleNamespace(proven=False,reason="Missing setup on fresh page")])

    def classify(self):
        with patch("review_guard.coverage",return_value=self.verdict):
            qa.classify(self.b,self.state,self.t,self.cases,self.report,Mock(),True)

    def test_reuses_actual_setup_without_dropping_assertions_or_sibling(self):
        before=copy.deepcopy(self.cases)
        checkpoint=copy.deepcopy(self.state["workspace_checkpoint"])
        with self.assertRaises(qa.PreconditionRetry):
            self.classify()
        self.assertEqual(self.cases[:2],before[:2])
        self.assertEqual(self.cases[2]["steps"],before[1]["steps"][:2]+before[2]["steps"])
        self.assertEqual(self.state["workspace_checkpoint"],checkpoint)
        self.assertEqual(self.t["precondition_retry"],"candidate")
        self.assertEqual(self.rows[-1]["status"],"FAIL")  # Not an invented PASS.
        self.assertFalse(qa.repair_precondition(self.state,self.t,self.cases,self.rows,self.cases[2],self.rows[2]))
        self.rows[-1]=dict(status="PASS")
        self.report["qa_transitions"][-1]="FAIL_TO_PASS"
        self.classify()

    def test_proven_defect_is_not_rewritten(self):
        before=copy.deepcopy(self.cases)
        self.verdict.checks[0].proven=True
        self.classify()
        self.assertEqual(self.cases,before)
        self.assertEqual(self.state["qa_owner"],"Developer")

    def test_protected_or_unproven_setup_stays_unchanged(self):
        for condition in ("saved","operator","stale","unconfirmed","regression","wrong_click","no_setup"):
            with self.subTest(condition=condition):
                self.setUp()
                if condition=="saved":self.state["qa_previous"]=3
                if condition=="operator":self.t["operator_qa"]="Keep my own test"
                if condition=="stale":self.t["qa_comparison"]["head"]="old"
                if condition=="unconfirmed":self.t["reproductions"][0]["confirmed"]=False
                if condition=="regression":self.t["qa_comparison"]["checks"][0]["transition"]="PASS_TO_FAIL"
                if condition=="wrong_click":self.cases[2]["steps"][1]=dict(action="click",selector="#other")
                if condition=="no_setup":self.rows[1]["status"]="FAIL"
                if condition=="wrong_click":self.t["qa_comparison"]["suite"]=qa_baseline.fingerprint(self.cases)
                before=copy.deepcopy(self.cases)
                self.assertFalse(qa.repair_precondition(self.state,self.t,self.cases,self.rows,self.cases[2],self.rows[2]))
                self.assertEqual(self.cases,before)

    def test_invalid_operation_can_be_replanned_beside_reproduced_active_failure(self):
        self.rows[1]=dict(status="UNVERIFIED",failure_kind="test",detail="Not editable")
        self.report["qa_transitions"][1]="UNVERIFIED"
        self.t["qa_comparison"]["checks"][1].update(before="UNVERIFIED",transition="UNVERIFIED")
        with self.assertRaises(qa.BrowserTestError):
            self.classify()
        self.assertEqual(list(self.t["invalid_browser"]),["Restart"])
        self.assertEqual(self.rows[-1]["status"],"FAIL")

    def test_worker_replays_candidate_and_commits_only_after_repaired_suite_passes(self):
        from tests.legacy import test_workspace_build as wb
        from tests.legacy import test_manager as tm
        wb.Builds.setUp(self)
        self.start=lambda:wb.Builds.start(self)
        self.brief.update(prompt="Fix restart status",automatic_qa=True,lock_html=False,
                          autonomy=True,qa_model="review",repairs=0)
        initial='<button id="restart">Restart</button><div id="overlay" hidden></div><p id="status">Old</p>'
        revised=initial.replace("Old","New")
        self.assertEqual(self.client.put(self.url+"/file",json=dict(path="index.html",content=initial)).status_code,200)
        self.client.post(self.url+"/git",json=dict(action="commit",message="base",version=wb.Builds.history(self)["version"])).raise_for_status()
        # Worker plan names are bound to this single ticket.
        original=copy.deepcopy(self.cases)
        for case in original:case["name"]="[T1] "+case["name"]
        candidate_runs=[]
        edits=[]
        def answer(b,instruction,data,plan):
            if plan=="qa_plan":return tm.output(dict(cases=original))
            if plan=="qa_scope":
                return tm.output(dict(matches=[dict(case=i,ticket=1,evidence="direct",reason="Restart behaviour")
                    for i in range(1,len(data["cases"])+1)]))
            if plan=="ws_read":return wb.read("index.html")
            if plan=="ws_edit":
                edits.append(plan)
                return wb.edit(("index.html","Old","New"))
            if plan=="coverage":return tm.output(dict(checks=[dict(proven=False,reason="Missing setup on fresh page")]))
            self.fail("Unexpected model stage: "+str(plan))
        def browser(bundle,game,entry=None,cases=None):
            import base64
            html=base64.b64decode(bundle[entry]["data"]).decode()
            rows=[]
            for case in cases or []:
                if case["name"]==original[-1]["name"]:
                    if "New" in html:
                        candidate_runs.append(copy.deepcopy(case))
                        self.assertEqual((self.root/"index.html").read_text(),initial)
                    if case["steps"][0]["action"]=="visible":
                        rows.append(copy.deepcopy(self.rows[-1]))
                        continue
                rows.append(dict(status="PASS",detail="Browser assertions passed"))
            return dict(issues=[],qa_results=rows)
        with patch.object(tm.developer,"check",side_effect=browser):
            result=wb.Builds.job(self,answer)["result"]
        self.assertTrue(result["passed"],result["log"])
        self.assertEqual(edits,["ws_edit"])
        self.assertEqual(len(result["commits"]),1)
        self.assertTrue(any(x["steps"][0]["action"]=="hidden" for x in candidate_runs))
        self.assertEqual((self.root/"index.html").read_text(),revised)
