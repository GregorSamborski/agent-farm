"""Serial review/measurement regressions using authored Node module fixtures.

Node runs ONLY the small trusted fixture below, never farm-generated tests or
workspace code. The actual worker continues to execute probes in Chromium.
Model replies are controlled; positive/negative product measurements are real.
"""
import base64,copy,json,shutil,subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

import httpx
import module_test_queue as queue
import qa_lab
import ticket_qa
import workspace_subtasks
import evolution
import qa_pipeline

BASE="export const variant = seed => 'normal';"
GOOD="export const variant = seed => seed % 2 ? 'runner' : 'normal';"
BAD="export const variant = seed => 'normal';"
PROBE="""const {variant}=await import('./product.mjs');
return [{name:'seed7',actual:variant(7),expected:'runner'},
{name:'seed8',actual:variant(8),expected:'normal'}];"""
CONSTANT="return [{name:'seed7',actual:'runner',expected:'runner'}];"
EMPTY="return [];"
NULL_ONLY="return [{name:'seed7',actual:null,expected:'runner'}];"
APPROVE='{"decision":"approve","reason":"Checks deterministic production entry point"}'
PASS='{"decision":"complete","reason":"Actual seeded variant measurements pass"}'
FAIL='{"decision":"defect","reason":"Production variant differs on seed 7"}'
REJECT='{"decision":"reject","reason":"Constant rows do not call production code"}'

def program(body):
    return json.dumps(dict(method="javascript",body=body,purpose="Check seeded variant"))

def bundle(source):
    return {"product.mjs":dict(data=base64.b64encode(source.encode()).decode())}

class Config(SimpleNamespace):
    def model_copy(self,update):
        return Config(**(vars(self)|update))

@unittest.skipUnless(shutil.which("node"),"Node required for actual component fixture")
class SerialQueue(unittest.TestCase):
    def setUp(self):
        self.t=dict(task="Add seeded variant",check="Deterministic seeded simulation of variants",owner="dev",status="active")
        self.s=dict(qa_candidate_planning=True,log=[],tickets=[self.t],qa_cases=[],qa_bindings={},workspace_head="head",
                    workspace_checkpoint=dict(candidate=dict(body=dict(diff="old",actor="dev"))))
        self.b=Config(autonomy=True,qa_model="qa",reviewer="critic",diagnostician="other",alternate="",model="dev",third="",rescue_pool="local")
        self.events=[]
        self.executions=0

    def execute_fixture(self,files,body,progress):
        # Safety: only the predefined fixture test bodies may run in Node.
        self.assertIn(body,(PROBE,EMPTY,NULL_ONLY))
        active=queue.active(self.t["module_queue"])
        self.assertEqual(active["status"],"RUNNING")
        self.assertTrue(queue.approved(active,"dev"))
        self.events.append(("execute",active["id"]))
        self.executions+=1
        with tempfile.TemporaryDirectory() as root:
            Path(root,"product.mjs").write_bytes(base64.b64decode(files["product.mjs"]["data"]))
            raw=subprocess.check_output(["node","--input-type=module","-e",
                "async function measure(){\n"+body+"\n}\nconsole.log(JSON.stringify(await measure()));"],
                cwd=root,text=True,timeout=10)
        try:return qa_lab.parse_observations(raw)
        except ValueError as exc:raise qa_lab.InvalidProbe(str(exc)) from exc

    def run_case(self,source,answers):
        cp=copy.deepcopy(self.s["workspace_checkpoint"])
        def generate(cfg,prompt,packet,phase):
            self.events.append((phase,cfg.model))
            answer=next(answers)
            if isinstance(answer,Exception):raise answer
            return answer
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,models:[m for m in models if m]),patch("delegation.local",return_value=True),patch("qa_lab.sample",side_effect=self.execute_fixture):
            try:return qa_lab.run_single(self.b,self.s,self.t,[],bundle(source),"index.html",[],{},lambda:("index.html",bundle(BASE)),Mock(),False)
            finally:self.assertEqual(self.s["workspace_checkpoint"],cp)

    def test_actual_good_product_passes_only_after_review_and_measurement(self):
        result=self.run_case(GOOD,iter([program(PROBE),APPROVE,PASS]))
        self.assertEqual(result[0]["status"],"PASS")
        self.assertEqual([x[0] for x in self.events],["qa_program","qa_test_review","execute","execute","qa_audit"])
        row=self.t["module_queue"]["tests"][0]
        self.assertEqual(row["status"],"VERIFIED_PASS")
        self.assertEqual(row["baseline"]["seed7"]["actual"],"normal")
        self.assertEqual(row["candidate"]["seed7"]["actual"],"runner")
        self.assertEqual(row["approval"]["reviewer"],"critic")
        self.assertNotEqual(row["author"],row["approval"]["reviewer"])

    def test_actual_bad_product_fails_keeps_case_through_repair_and_resume(self):
        with self.assertRaises(qa_lab.ProductFailure):
            self.run_case(BAD,iter([program(PROBE),APPROVE,FAIL]))
        row=self.t["module_queue"]["tests"][0]
        self.assertEqual(row["status"],"VERIFIED_FAIL")
        self.assertTrue(row["required"])
        self.assertTrue(row["protected"])
        self.assertEqual(row["candidate"]["seed7"]["actual"],"normal")
        fid=row["id"]
        # Model replacement and a new staged diff must not reauthor the case.
        self.t=copy.deepcopy(self.t)
        self.s["tickets"]=[self.t]
        self.b.qa_model="replacement"
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="repaired"
        self.events.clear()
        result=self.run_case(GOOD,iter([APPROVE,PASS]))
        self.assertEqual([x[0] for x in self.events],["qa_test_review","execute","execute","qa_audit"])
        row=self.t["module_queue"]["tests"][0]
        self.assertEqual(row["id"],fid)
        self.assertEqual(row["status"],"VERIFIED_PASS")
        self.assertEqual(row["previous_result"]["candidate"]["seed7"]["actual"],"normal")
        self.assertEqual(result[0]["status"],"PASS")

    def test_pre_review_rejects_bad_test_before_execution(self):
        # After rejection the next author gets targeted repair context. Invalid
        # repair replies are intentionally exhausted; the product must not run.
        result=self.run_case(GOOD,iter([program(CONSTANT),REJECT,ValueError("Output truncated"),ValueError("Output truncated")]))
        self.assertEqual(result,[])
        self.assertEqual(self.executions,0)
        row=self.t["module_queue"]["tests"][0]
        self.assertEqual(row["status"],"REJECTED")
        self.assertIn("Constant rows",row["result_reason"])
        self.assertTrue(queue.rejected(self.t["module_queue"],CONSTANT,row["revision"]))
        self.assertNotIn("module_test",self.t)

    def test_invalid_runtime_rows_are_test_rejection_not_product_failure(self):
        result=self.run_case(GOOD,iter([program(EMPTY),APPROVE,program(EMPTY),program(EMPTY)]))
        self.assertEqual(result,[])
        self.assertEqual(self.executions,1)
        self.assertEqual(self.t["module_queue"]["tests"][0]["status"],"REJECTED")
        self.assertNotIn("lab_defect",self.t)

    def test_null_only_candidate_does_not_get_product_defect_verdict(self):
        result=self.run_case(GOOD,iter([program(NULL_ONLY),APPROVE,program(NULL_ONLY),program(NULL_ONLY)]))
        self.assertEqual(result,[])
        self.assertEqual(self.executions,2)
        self.assertEqual(self.t["module_queue"]["tests"][0]["status"],"REJECTED")
        self.assertNotIn("lab_defect",self.t)

    def test_unavailable_review_retains_pending_without_running(self):
        self.b.diagnostician=""
        result=self.run_case(GOOD,iter([program(PROBE),httpx.ReadTimeout("review timeout")]))
        self.assertEqual(result,[])
        self.assertEqual(self.executions,0)
        row=self.t["module_queue"]["tests"][0]
        self.assertEqual(row["status"],"UNVERIFIED")
        self.assertFalse(row["required"])
        self.t.pop("lab_tried",None)
        self.events.clear()
        result=self.run_case(GOOD,iter([APPROVE,PASS]))
        self.assertEqual([x[0] for x in self.events],["qa_test_review","execute","execute","qa_audit"])
        self.assertEqual(result[0]["status"],"PASS")

    def test_review_timeout_hands_off_exact_draft(self):
        result=self.run_case(GOOD,iter([program(PROBE),httpx.ReadTimeout("review timeout"),APPROVE,PASS]))
        self.assertEqual(result[0]["status"],"PASS")
        self.assertEqual([x for x in self.events if x[0]=="qa_test_review"],[("qa_test_review","critic"),("qa_test_review","other")])
        self.assertEqual(len(self.t["module_queue"]["tests"]),1)
        self.assertEqual(self.executions,2)
        self.assertEqual(self.t["module_queue"]["tests"][0]["approval"]["reviewer"],"other")

    def test_protected_failed_test_cannot_be_discarded_by_reviewer(self):
        with self.assertRaises(qa_lab.ProductFailure):
            self.run_case(BAD,iter([program(PROBE),APPROVE,FAIL]))
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="new"
        result=self.run_case(GOOD,iter([REJECT]))
        self.assertEqual(result,[])
        row=self.t["module_queue"]["tests"][0]
        self.assertTrue(row["required"])
        self.assertTrue(row["protected"])
        self.assertEqual(row["status"],"UNVERIFIED")
        self.assertEqual(self.executions,2)

    def test_outstanding_case_cannot_be_subdivided_or_replaced(self):
        with self.assertRaises(qa_lab.ProductFailure):
            self.run_case(BAD,iter([program(PROBE),APPROVE,FAIL]))
        self.s["workspace_checkpoint"].pop("candidate")
        self.t.update(kind="IMPLEMENT",total_tries=4,subdivision_requested=True)
        self.b.auto_split=True;self.b.automatic_qa=True;self.b.cards=[]
        self.assertFalse(workspace_subtasks.eligible(self.b,self.s,[self.t],self.t))
        self.assertFalse(workspace_subtasks.install(self.s,[self.t],1,[],[]))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=Mock())):
            self.assertFalse(evolution.split(self.b,self.s,[self.t],1,Mock(),"repair"))
        self.t["runtime_contract"]={"would":"bypass"}
        self.assertTrue(qa_lab.module_goal(self.s,self.t,[]))
        with patch.object(qa_pipeline,"plan",side_effect=AssertionError("Must not generate substitute")):
            qa_pipeline.stage_plan(self.b,self.s,self.t,1,[],{},"index.html",{},Mock())
        self.b.autonomy=False
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=Mock())),self.assertRaises(ticket_qa.Blocked):
            qa_lab.run_single(self.b,self.s,self.t,[],bundle(GOOD),"index.html",[],{},Mock(),Mock(),False)

    def test_queue_is_scoped_to_stage_and_head(self):
        original=queue.for_ticket(self.t,"head")
        row=queue.submit(original,PROBE,"Check variants","qa","rev")
        queue.approve(row,"critic","Independent approval","dev")
        self.assertIs(queue.outstanding(self.t,"head"),row)
        self.assertIsNone(queue.outstanding(self.t,"another-head"))
        self.assertIsNone(queue.outstanding(dict(self.t,check="Different contract"),"head"))
        self.assertIsNone(queue.active(queue.for_ticket(self.t,"another-head")))

if __name__=="__main__":unittest.main()
