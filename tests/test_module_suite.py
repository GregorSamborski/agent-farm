"""Actual trusted Node fixtures with controlled model reviews, no live farm required."""
import copy,json,shutil,subprocess,tempfile,unittest
import httpx
from pathlib import Path
from unittest.mock import patch,Mock
from types import SimpleNamespace
import qa_lab
import module_suite
import module_test_queue as queue
from test_module_queue import Config,bundle,program,APPROVE,PASS,FAIL

BASE="export const first=0, second=0, third=0, preserved=7;"
BAD="export const first=1, second=0, third=1, preserved=7;"
GOOD="export const first=1, second=1, third=1, preserved=7;"
FIELDS=["first","second","third","preserved"]
BODIES={name:f"const p=await import('./product.mjs'); return [{{name:'{name}',actual:p.{name},expected:{7 if name=='preserved' else 1}}}];" for name in FIELDS}
PLAN=json.dumps(dict(cases=[dict(name=name,check="Measure "+name+" production value",kind="preserve" if name=="preserved" else "change") for name in FIELDS]))

@unittest.skipUnless(shutil.which("node"),"Node required for fixture")
class Suite(unittest.TestCase):
    def setUp(self):
        self.t=dict(task="Add three variants",check="Deterministic seeded simulation of variants and preserve prior behavior",owner="dev",status="active")
        self.s=dict(qa_candidate_planning=True,log=[],tickets=[self.t],qa_cases=[],qa_bindings={},workspace_head="head",
                    workspace_checkpoint=dict(candidate=dict(body=dict(diff="old",actor="dev"))))
        self.b=Config(autonomy=True,qa_model="qa",reviewer="critic",diagnostician="other",alternate="",model="dev",third="",rescue_pool="local")
        self.events=[]
        self.source=BAD
        self.bodies=dict(BODIES)

    def execute(self,files,body,progress):
        self.assertIn(body,self.bodies.values())
        case=next(c for c in self.t["module_suite"]["cases"] if self.bodies[c["task"]]==body)
        active=queue.active(case["module_queue"])
        self.assertTrue(queue.approved(active,"dev"))
        self.events.append(("execute",case["task"]))
        with tempfile.TemporaryDirectory() as root:
            import base64
            Path(root,"product.mjs").write_bytes(base64.b64decode(files["product.mjs"]["data"]))
            raw=subprocess.check_output(["node","--input-type=module","-e","async function measure(){"+body+"}\nconsole.log(JSON.stringify(await measure()));"],cwd=root,text=True,timeout=10)
        return qa_lab.parse_observations(raw)

    def generate(self,cfg,prompt,packet,phase):
        self.events.append((phase,packet.get("task")))
        if phase=="qa_module_plan":return PLAN
        if phase=="qa_test_review":
            self.assertNotEqual(cfg.model,"dev")
            if packet.get("plan_review"):return json.dumps(dict(cases=[dict(case=i+1,decision="keep",reason="Valid focused behavior",baseline=dict(path="product.mjs",line=1)) for i in range(len(packet["proposal"]))],missing=[]))
            return APPROVE
        if phase=="qa_program":
            # Models occasionally return a full function despite the body contract.
            return program("async function measure() {\n"+self.bodies[packet["task"]]+"\n}")
        if phase=="qa_audit":return FAIL if packet["candidate_failed"] else PASS
        raise AssertionError(phase)

    def run_suite(self):
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=self.generate)),patch("delegation.available",side_effect=lambda b,s,models:[m for m in models if m]),patch("delegation.local",return_value=True),patch("qa_lab.sample",side_effect=self.execute):
            return qa_lab.run(self.b,self.s,self.t,[],bundle(self.source),"index.html",[],{},lambda:("index.html",bundle(BASE)),Mock(),False)

    def test_initial_plan_approval_requires_actual_baseline_reference(self):
        original=self.generate
        self.source=GOOD
        def generate(cfg,prompt,packet,phase):
            if packet.get("plan_review"):
                self.assertIn("1: "+BASE,packet["baseline_modules"]["product.mjs"])
                self.assertIn("1: "+GOOD,packet["candidate_modules"]["product.mjs"])
                raw=json.loads(original(cfg,prompt,packet,phase))
                raw["cases"][0]["baseline"]["line"]=999
                return json.dumps(raw)
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(self.run_suite(),[])
        self.assertEqual(self.t["module_suite"]["status"],"PENDING_REVIEW")
        self.assertFalse(any(phase=="execute" for phase,_ in self.events))

    def classification_conflict(self,field="first"):
        case=self.seed_rejections(field)
        serial=case["module_queue"]
        serial.update(tests=[],rejected=[])
        case["obligation"]="preserve" if field=="first" else "change"
        row=queue.submit(serial,self.bodies[field],"Measure real behavior","qa","module63:old:head")
        queue.approve(row,"critic","Independent legitimate draft","dev")
        expected=1 if field=="first" else 7
        queue.record_rows(row,"baseline",{field:dict(name=field,actual=0 if field=="first" else 7,expected=expected)})
        queue.record_rows(row,"candidate",{field:dict(name=field,actual=expected,expected=expected)})
        queue.reject(serial,row,"comparison",qa_lab.BASELINE_CLASSIFICATION_ERRORS[case["obligation"]])
        return case,row

    def test_measured_classification_conflict_reopens_only_exact_test(self):
        self.source=GOOD
        case,row=self.classification_conflict()
        self.b.third="spare"
        original=self.generate
        rejected=copy.deepcopy(row)
        review_calls=[]
        def generate(cfg,prompt,packet,phase):
            if packet.get("classification_review"):
                self.assertNotEqual(cfg.model,"other")
                return json.dumps(dict(decision="complete",classification_supported=True,reason="Baseline has zero and new requirement needs one"))
            if packet.get("plan_challenge"):
                self.assertEqual(cfg.model,"other")
                self.assertEqual(packet["baseline_observations"],rejected["baseline"])
                self.assertEqual(packet["test"],rejected["body"])
                self.assertEqual(packet["approved_kind"],"preserve")
                self.assertIn("first=0",packet["baseline_modules"]["product.mjs"])
                review_calls.append(cfg.model)
                return json.dumps(dict(decision="reclassify",reason="First is new behavior; prior source returns zero",baseline=dict(path="product.mjs",line=1)))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        case["lab_diagnosis"]=dict(status="test",remaining=0,revision="module63:old:head",reason="Exhausted original diagnosis")
        self.assertEqual(len(self.run_suite()),4)
        self.assertEqual(review_calls,["other"])
        self.assertEqual(case["obligation"],"change")
        self.assertEqual(case["plan_challenge"]["rejected_measurement"],rejected)
        self.assertEqual(case["plan_challenge"]["previous_diagnosis"]["remaining"],0)
        self.assertEqual(row["status"],"VERIFIED_PASS")
        self.assertEqual(len(case["module_queue"]["tests"]),1)
        self.assertFalse(any(event in self.events for event in [("qa_module_plan",self.t["task"]),("qa_program","first")]))
        self.assertEqual(sum(event==("execute","first") for event in self.events),2)
        reviewer=Mock(side_effect=AssertionError("Verified proof must not be re-reviewed"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=reviewer)):
            self.assertFalse(module_suite.challenge_plan(self.b,self.s,self.t["module_suite"],case,bundle(GOOD),
                         lambda:("index.html",bundle(BASE)),"dev",["other"],set(),Mock(),set()))
        reviewer.assert_not_called()

    def test_conflict_review_keep_does_not_change_or_reopen_measurement(self):
        case,row=self.classification_conflict()
        original=copy.deepcopy(row)
        plan=self.t["module_suite"]
        review=Mock(return_value=json.dumps(dict(decision="keep",reason="Test checks the wrong expectation for this obligation")))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=review)),patch("delegation.available",side_effect=lambda b,s,models:models),patch("delegation.local",return_value=True):
            for _ in range(2):
                self.assertFalse(module_suite.challenge_plan(self.b,self.s,plan,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["other"],set(),Mock(),set()))
        self.assertEqual(review.call_count,1)
        self.assertEqual(case["obligation"],"preserve")
        self.assertEqual(row,original)
        self.assertEqual(case["plan_challenge"]["decision"],"keep")

    def test_unrelated_or_ungrounded_challenge_cannot_reclassify(self):
        case,row=self.classification_conflict()
        plan=self.t["module_suite"]
        review=Mock(return_value=json.dumps(dict(decision="reclassify",reason="Claim without a visible excerpt",baseline=dict(path="missing.mjs",line=1))))
        attempted=set()
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=review)),patch("delegation.available",side_effect=lambda b,s,models:models),patch("delegation.local",return_value=True):
            for _ in range(2):
                self.assertFalse(module_suite.challenge_plan(self.b,self.s,plan,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["other"],set(),Mock(),attempted))
        self.assertEqual(review.call_count,2)
        self.assertEqual(case["obligation"],"preserve")
        self.assertEqual(row["status"],"REJECTED")
        self.assertNotIn("plan_challenge",case)

    def test_last_change_cannot_be_removed_and_old_head_cannot_trigger(self):
        case,row=self.classification_conflict("preserved")
        plan=self.t["module_suite"]
        for sibling in plan["cases"]:
            if sibling is not case:sibling["obligation"]="preserve"
        review=Mock(return_value=json.dumps(dict(decision="reclassify",reason="Baseline already has the preserved production value",baseline=dict(path="product.mjs",line=1))))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=review)),patch("delegation.available",side_effect=lambda b,s,models:models),patch("delegation.local",return_value=True):
            row["revision"]="module63:old:some-other-head"
            self.assertFalse(module_suite.challenge_plan(self.b,self.s,plan,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["other"],set(),Mock(),set()))
            review.assert_not_called()
            row["revision"]="module63:old:head"
            self.assertFalse(module_suite.challenge_plan(self.b,self.s,plan,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["other"],set(),Mock(),set()))
        self.assertEqual(case["obligation"],"change")
        self.assertEqual(row["status"],"REJECTED")
        self.assertIn("final required change",case["plan_challenge"]["blocked"])

    def test_absence_reference_requires_actual_new_module(self):
        prior=bundle(BASE)
        candidate=dict(prior)
        candidate["new.mjs"]=prior["product.mjs"]
        ref=module_suite.BaselineReference(path="new.mjs",absent=True)
        self.assertEqual(module_suite.baseline_evidence(ref,"change",{},prior,candidate),dict(path="new.mjs",absent=True))
        with self.assertRaises(ValueError):module_suite.baseline_evidence(ref,"preserve",{},prior,candidate)
        with self.assertRaises(ValueError):module_suite.baseline_evidence(ref,"change",{},candidate,candidate)

    def test_unmeasured_dispute_allows_one_focused_correction(self):
        case,row=self.classification_conflict()
        serial=case["module_queue"]
        old=queue.submit(serial,"return []; // invalid import","Missing module","qa","module63:old:head")
        queue.approve(old,"critic","Approved before execution","dev")
        queue.unverified(old,"baseline","Module unavailable")
        queue.dispute(serial,old,"other","dev","Invalid direct import path")
        review=Mock(return_value=json.dumps(dict(decision="repair_test",reason="Use the actual import from the bundle root")))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=review)),patch("delegation.available",side_effect=lambda b,s,models:models),patch("delegation.local",return_value=True):
            for expected in [True,False]:
                self.assertEqual(module_suite.challenge_plan(self.b,self.s,self.t["module_suite"],case,bundle(GOOD),
                         lambda:("index.html",bundle(BASE)),"dev",["other"],set(),Mock(),set()),expected)
        self.assertEqual(case["lab_diagnosis"]["remaining"],1)
        self.assertEqual(review.call_count,1)
        self.assertEqual(queue.disputed(serial),[old])
        self.assertTrue(old["required"])
        self.assertEqual(row["status"],"REJECTED")

    def test_foreman_can_commission_source_investigation(self):
        self.investigate_source=True
        self.test_changed_candidate_reopens_disputed_obligation_not_old_budget()

    def test_keep_grants_one_correction_without_changing_proof(self):
        case,row=self.classification_conflict()
        case["plan_challenge"]=dict(head="head",decision="keep",reviewer="other",test_id=row["id"],measured_revision=row["revision"])
        self.assertFalse(module_suite.retained_correction(case,"head","other"))
        self.assertTrue(module_suite.retained_correction(case,"head",row["revision"]))
        self.assertFalse(module_suite.retained_correction(case,"head",row["revision"]))
        self.assertEqual(row["status"],"REJECTED")
        self.assertEqual(case["lab_diagnosis"]["remaining"],1)

    def test_duplicate_id_uses_current_pass_and_resolves_test_block(self):
        self.source=GOOD
        self.run_suite()
        case=self.t["module_suite"]["cases"][0]
        rows=case["module_queue"]["tests"]
        current=rows[-1]
        old=dict(current,status="REJECTED",revision="module63:previous:head",required=False)
        rows.insert(0,old)
        case["lab_diagnosis"]=dict(status="test",remaining=0)
        def audit(cfg,prompt,packet,phase):
            self.assertIn("T1",packet["test_blocks"])
            return json.dumps(dict(decision="incomplete",test_block_id="T1",reason="The probe omits a required behavior"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=audit)),patch("delegation.available",side_effect=lambda b,s,m:m),patch("delegation.local",return_value=True):
            module_suite.recheck_legacy_proof(self.b,self.s,case,bundle(GOOD),lambda:("",bundle(BASE)),"dev",["other","spare"],set(),Mock())
        self.assertEqual(old["status"],"REJECTED")
        self.assertEqual(current["status"],"DISPUTED")
        self.assertEqual(current["dispute"]["test_quote"],current["body"][:360])

    def test_batch_continues_after_fail_and_reuses_all_tests_on_new_revision(self):
        with self.assertRaisesRegex(qa_lab.ProductFailure,"3 passed, 1 failed, 0 unverified"):
            self.run_suite()
        cases=self.t["module_suite"]["cases"]
        self.assertEqual([x["status"] for x in cases],["VERIFIED_PASS","VERIFIED_FAIL","VERIFIED_PASS","VERIFIED_PASS"])
        self.assertNotIn("module_test",self.t)
        self.assertEqual([x[1] for x in self.events if x[0]=="execute"],[x for f in FIELDS for x in (f,f)])
        fingerprints=[c["module_queue"]["tests"][0]["id"] for c in cases]
        # Resume same candidate: no previously settled case reruns.
        self.events.clear()
        with self.assertRaises(qa_lab.ProductFailure):self.run_suite()
        self.assertEqual(self.events,[])
        # Repaired candidate: all required tests run, including old PASS cases.
        self.source=GOOD
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="repaired"
        self.events.clear()
        evidence=self.run_suite()
        self.assertEqual(len(evidence),4)
        self.assertEqual(len(self.t["module_tests"]),4)
        self.assertEqual([c["module_queue"]["tests"][0]["id"] for c in cases],fingerprints)
        self.assertFalse(any(x[0] in ("qa_module_plan","qa_program") for x in self.events))
        self.assertEqual(len([x for x in self.events if x[0]=="execute"]),8)
        self.assertFalse(queue.outstanding(self.t,"head"))

    def test_rejected_plan_never_executes(self):
        self.generate=lambda cfg,prompt,packet,phase: PLAN if phase=="qa_module_plan" else json.dumps(dict(cases=[dict(case=i+1,decision="revise",reason="Missing required boundary") for i in range(len(packet["proposal"]))],missing=["Required boundary not covered"]))
        self.assertEqual(self.run_suite(),[])
        self.assertEqual(self.events,[])
        self.assertEqual(self.t["module_suite"]["status"],"PENDING_PLAN")
        self.assertTrue(self.t["module_suite"]["rejected"])
        self.assertTrue(queue.outstanding(self.t,"head"))

    def test_plan_correction_preserves_valid_cases(self):
        original=self.generate
        self.source=GOOD
        calls=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_module_plan" and packet.get("kept"):
                self.assertEqual(len(packet["kept"]),3)
                calls.append("correct")
                return json.dumps(dict(cases=[json.loads(PLAN)["cases"][1]]))
            if phase=="qa_test_review" and packet.get("plan_review") and not calls:
                return json.dumps(dict(cases=[dict(case=i+1,decision="revise" if i==1 else "keep",reason="Clarify exact measured value" if i==1 else "Valid focused behavior",baseline=dict(path="product.mjs",line=1)) for i in range(4)],missing=["Second exact production value"]))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(len(self.run_suite()),4)
        self.assertEqual(calls,["correct"])
        self.assertEqual(len(self.t["module_suite"]["rejected"]),1)

    def test_generic_review_rotates_without_execution(self):
        original=self.generate
        self.source=GOOD
        critics=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_test_review" and packet.get("plan_review"):
                critics.append(cfg.model)
                if len(critics)==1:return '{"decision":"reject","reason":"Generic rejection"}'
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(len(self.run_suite()),4)
        self.assertNotEqual(critics[0],critics[1])

    def test_timeout_not_repeated_across_obligations(self):
        original=self.generate
        self.source=GOOD
        reviewers=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_test_review" and not packet.get("plan_review"):
                reviewers.append(cfg.model)
                if cfg.model=="critic":raise httpx.ReadTimeout("Ollama stream deadline exceeded")
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(len(self.run_suite()),4)
        self.assertEqual(reviewers.count("critic"),1)

    def test_only_two_models_pause_without_repeating_timeout(self):
        original=self.generate
        self.b.diagnostician=""
        self.b.model="" # Product author is not an eligible local role
        self.source=GOOD
        reviewers=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_test_review" and not packet.get("plan_review"):
                reviewers.append(cfg.model)
                raise httpx.ReadTimeout("Ollama stream deadline exceeded")
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(self.run_suite(),[])
        self.assertEqual(reviewers,["critic"])
        self.assertFalse(any(x[0]=="execute" for x in self.events))
        self.assertEqual(self.t["module_suite"]["cases"][0]["module_queue"]["tests"][0]["status"],"UNVERIFIED")
        self.assertNotIn("module_test",self.t)

    def source_review(self,quote="second=0, third=1, preserved=7;",confirm=True):
        original=self.generate
        critics=[]
        self.bodies["second"]="const p=await import('./product.mjs'); return [{name:'seed7',actual:typeof p.second==='function'?p.second(7):null,expected:1}];"
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_module_plan":
                plan=json.loads(PLAN)
                plan["cases"][1]["check"]="Control production second(seed) with seed 7 and measure value 1"
                return json.dumps(plan)
            if (phase=="qa_test_review" and not packet.get("plan_review")
                    and packet["task"]=="second" and self.source==BAD):
                critics.append(cfg.model)
                if packet.get("source_confirmation") and not confirm:
                    return json.dumps(dict(decision="reject",reason="No positive source contradiction"))
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote=quote,
                    reason="Second is a constant, not the required seed-controlled production function"))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        return critics

    def test_corroborated_source_gap_routes_repair_without_fake_measurement(self):
        critics=self.source_review()
        with self.assertRaisesRegex(qa_lab.SourceContractGap,"not measured"):
            self.run_suite()
        cases=self.t["module_suite"]["cases"]
        self.assertEqual([x["status"] for x in cases],["VERIFIED_PASS","UNVERIFIED","VERIFIED_PASS","VERIFIED_PASS"])
        self.assertEqual(len(set(critics)),2)
        self.assertNotIn("dev",critics)
        self.assertNotIn("qa",critics)
        row=cases[1]["module_queue"]["tests"][0]
        self.assertEqual(row["status"],"UNVERIFIED")
        self.assertNotIn("baseline",row)
        self.assertNotIn("candidate",row)
        self.assertNotIn("module_test",self.t)
        self.assertEqual(cases[1]["source_gap"]["reviewers"],critics)
        self.assertEqual([v for phase,v in self.events if phase=="execute"],[x for f in ("first","third","preserved") for x in (f,f)])
        self.events.clear()
        with self.assertRaises(qa_lab.SourceContractGap):self.run_suite()
        self.assertEqual(self.events,[])
        self.source=GOOD.replace("second=1","second=seed => seed===7 ? 1 : 0")
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="repaired"
        self.assertEqual(len(self.run_suite()),4)
        self.assertNotIn("source_gap",cases[1])
        self.assertEqual(cases[1]["module_queue"]["tests"][0]["id"],row["id"])

    def test_fabricated_quote_or_disagreement_stays_unverified(self):
        for quote,confirm in [("This is not present in the candidate",True),("second=0, third=1, preserved=7;",False)]:
            with self.subTest(quote=quote,confirm=confirm):
                self.setUp()
                critics=self.source_review(quote,confirm)
                self.assertEqual(self.run_suite(),[])
                case=self.t["module_suite"]["cases"][1]
                self.assertNotIn("source_gap",case)
                self.assertEqual(case["status"],"UNVERIFIED")
                self.assertEqual(len(critics),2 if not confirm else 1)
                self.assertNotIn(("execute","second"),self.events)

    def test_source_claim_requires_two_independent_reviewers(self):
        self.b.diagnostician=""
        critics=self.source_review()
        self.assertEqual(self.run_suite(),[])
        self.assertEqual(len(critics),1)
        case=self.t["module_suite"]["cases"][1]
        self.assertIn("no second independent",case["detail"])
        self.assertNotIn("source_gap",case)

    def seed_rejections(self,field):
        # A resumed pre-fix-73 checkpoint with actual independently rejected drafts.
        plan=self.t["module_suite"]=dict(key=queue.scope_key(self.t,"head"),status="APPROVED",
            revision="old",rejected=[],cases=[dict(task=x["name"],check=x["check"],obligation=x["kind"],
                stage_contract=self.t["check"],stage_simulation=True,owner="dev",status="PENDING")
                for x in json.loads(PLAN)["cases"]])
        case=next(c for c in plan["cases"] if c["task"]==field)
        serial=queue.for_ticket(case,"head")
        for i in range(2):
            row=queue.submit(serial,"return []; // rejected "+str(i),"Invalid probe","qa","module63:old:head")
            queue.reject(serial,row,"draft_review","Invalid setup; actual production entry point needed")
        return case

    def test_resume_forces_diagnosis_before_third_draft_and_reuses_source_gate(self):
        critics=self.source_review()
        case=self.seed_rejections("second")
        case["check"]="Control production second(seed) with seed 7 and measure value 1"
        # Re-scope after editing the synthetic fixture contract.
        case["module_queue"]["key"]=queue.scope_key(case,"head")
        original=self.generate
        diagnosed=[]
        def generate(cfg,prompt,packet,phase):
            if packet.get("rejection_diagnosis"):
                diagnosed.append(cfg.model)
                self.assertEqual(len(packet["rejected_tests"]),2)
                self.assertNotIn("stage_contract",packet)
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        with self.assertRaises(qa_lab.SourceContractGap):self.run_suite()
        self.assertEqual(len(diagnosed),1)
        self.assertEqual(len(set(critics)),2)
        self.assertFalse(any(phase in ("qa_program","execute") and name=="second" for phase,name in self.events))
        self.assertEqual(case["status"],"UNVERIFIED")
        self.assertEqual([x["status"] for x in case["module_queue"]["tests"]],["REJECTED","REJECTED"])
        self.assertNotIn("module_test",self.t)
        self.source=GOOD.replace("second=1","second=seed => seed===7 ? 1 : 0")
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="repaired"
        self.assertEqual(len(self.run_suite()),4)

    def test_preservation_diagnosis_supplies_baseline_and_narrow_scope(self):
        self.source=GOOD
        case=self.seed_rejections("preserved")
        # Old drafts included a new feature in the preservation case.
        for r in case["module_queue"]["tests"]:
            r.update(failure_phase="comparison",baseline={"new":{"actual":0,"expected":1}},
                     candidate={"new":{"actual":1,"expected":1}},result_reason="Preservation test must pass on accepted baseline")
        original=self.generate
        calls=[]
        def generate(cfg,prompt,packet,phase):
            if packet.get("rejection_diagnosis"):
                self.assertIn("preserved=7",packet["baseline_modules"]["product.mjs"])
                self.assertIn("Preservation test must pass",packet["rejected_tests"][0]["reason"])
                calls.append("diagnosis")
                return json.dumps(dict(decision="reject",reason="Measure only the actual preserved value in both versions, not new behavior"))
            if packet.get("task")=="preserved" and phase=="qa_program":
                self.assertNotIn("stage_contract",packet)
                self.assertIn("baseline_modules",packet)
                self.assertIn("actual preserved value",packet["diagnosed_test_strategy"])
                self.assertNotIn("repair_test",packet)
                calls.append("draft")
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(len(self.run_suite()),4)
        self.assertEqual(calls,["diagnosis","draft"])
        self.assertEqual(case["status"],"VERIFIED_PASS")
        self.assertEqual(case["module_test"]["evidence"]["baseline_failures"],0)

    def test_diagnosed_correction_is_bounded_across_resume(self):
        self.source=GOOD
        case=self.seed_rejections("second")
        original=self.generate
        calls=[]
        def generate(cfg,prompt,packet,phase):
            if packet.get("rejection_diagnosis"):
                calls.append("diagnosis")
                return json.dumps(dict(decision="reject",reason="Measure the actual second production value only"))
            if packet.get("task")=="second":
                if phase=="qa_program":
                    calls.append("draft")
                    return program("return []; // another invalid draft "+str(len(calls)))
                if phase=="qa_test_review":
                    return json.dumps(dict(decision="reject",reason="This draft contains no actual product measurement"))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(self.run_suite(),[])
        self.assertEqual(calls,["diagnosis","draft","draft"])
        self.assertEqual(case["lab_diagnosis"]["remaining"],0)
        self.assertEqual(self.run_suite(),[])
        self.assertEqual(calls,["diagnosis","draft","draft"])
        self.assertIn("budget exhausted",case["detail"])
        self.assertNotIn("source_gap",case)
        self.assertNotIn("module_test",self.t)

    def test_foreman_can_commission_one_recovery_draft_after_other_cases(self):
        import foreman_control as fc
        self.source=GOOD
        case=self.seed_rejections("second")
        case["lab_diagnosis"]=dict(revision="module63:old:head",status="test",reviewer="critic",
                                   reason="Measure actual second production value",remaining=0)
        self.b.manager="manager"
        self.b.repairs=4
        original=self.generate
        calls=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="arbitrate":
                self.assertIn(("execute","preserved"),self.events)
                self.assertEqual(packet["evidence"]["machine_failure"]["kind"],"module_diagnosis_exhausted")
                target="draft_"+fc.fingerprint("other")[:12]
                self.assertIn(target,packet["choices"])
                calls.append("decision")
                return json.dumps(dict(target=target,reason="Use actual production value with independent expectation"))
            if phase=="qa_program" and packet.get("task")=="second":
                self.assertEqual(cfg.model,"other")
                self.assertIn("Foreman:",packet["diagnosed_test_strategy"])
                calls.append("draft")
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(len(self.run_suite()),4)
        self.assertEqual(calls,["decision","draft"])
        self.assertEqual(self.t["foreman_decisions"][-1]["outcome"],"verified")
        self.assertEqual(case["status"],"VERIFIED_PASS")
        self.assertTrue(queue.approved(case["module_queue"]["tests"][-1],"dev"))

    def test_exhausted_foreman_drafts_require_grounded_triage_before_more_tests(self):
        import foreman_control as fc
        case=self.seed_rejections("second")
        case["check"]="Control production second(seed) with seed 7 and measure value 1"
        case["module_queue"]["key"]=queue.scope_key(case,"head")
        case["lab_diagnosis"]=dict(revision="module63:old:head",status="test",reviewer="critic",reason="Prior test repair failed",remaining=0)
        scope="module:"+queue.scope_key(case,"head")
        self.t["foreman_decisions"]=[dict(scope=scope,incident=str(i),action="draft_"+fc.fingerprint("qa")[:12],
            reason="Try again",manager="manager",outcome="unverified") for i in range(fc.MAX_DECISIONS)]
        self.b.manager="manager"
        self.b.repairs=4
        original=self.generate
        calls=[]
        quote="export const first=1, second=0, third=1, preserved=7;"
        def generate(cfg,prompt,packet,phase):
            if phase=="arbitrate":
                self.assertFalse(any(k.startswith("draft_") for k in packet["choices"]))
                target="triage_"+fc.fingerprint("critic")[:12]
                self.assertIn(target,packet["choices"])
                return json.dumps(dict(target=target,reason="Determine whether production supports the requested input"))
            if packet.get("recovery_triage"):
                calls.append(cfg.model)
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote=quote,reason="Production constant positively contradicts requested seeded function"))
            if packet.get("source_confirmation"):
                calls.append(cfg.model)
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote=quote,reason="Actual constant does not implement the required function"))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        with self.assertRaises(qa_lab.SourceContractGap):self.run_suite()
        self.assertEqual(len(set(calls)),2)
        self.assertFalse(any(phase in ("qa_program","execute") and name=="second" for phase,name in self.events))
        self.assertEqual(case["source_gap"]["quote"],quote)
        self.assertEqual(self.t["foreman_decisions"][-1]["outcome"],"source_concern")

    def test_triage_does_not_authorize_unsubstantiated_test_correction(self):
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        packet=dict(task=case["task"],acceptance=case["check"],modules={"product.mjs":BAD})
        def generate(cfg,prompt,packet,phase):
            return json.dumps(dict(decision="test_correction",path="product.mjs",quote="Made up production entry point",setup="Call missing function",reason="Unsupported test strategy"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)):
            result,problem=qa_lab.triage_obligation(self.b,self.s,case,serial,"module63:old:head",packet,bundle(BAD),"dev",["qa","critic","other"],set(),Mock(),"critic")
        self.assertIsNone(result)
        self.assertIn("No grounded executable",problem)
        self.assertNotIn("source_gap",case)

    def test_legacy_invalid_quote_gets_improved_capability_in_same_scope(self):
        import foreman_control as fc
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        scope=queue.scope_key(case,"head")
        prior="triage_"+fc.fingerprint("critic")[:12]
        self.t["foreman_decisions"]=[
            dict(scope="module:"+scope,action="draft_old",outcome="unverified"),
            dict(scope="module-triage-v1:"+scope,action=prior,outcome="unverified",
                 outcome_reason="Uncorroborated source concern: exact visible candidate quote required")]
        new="triage_grounded_"+fc.fingerprint("critic")[:12]
        def choose(b,state,t,actual_scope,evidence,options,*args,**kwargs):
            self.assertEqual(actual_scope,"module-triage-v1:"+scope)
            self.assertNotIn(prior,options)
            self.assertIn(new,options)
            self.assertFalse(any(k.startswith("draft_") for k in options))
            return dict(action=new)
        with patch.object(fc,"choose",side_effect=choose):
            _,action=qa_lab.recover_obligation(self.b,self.s,self.t,case,serial,"module63:old:head",
                dict(modules={"product.mjs":BAD}),bundle(BAD),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(action,("triage","critic"))

    def test_fix77_failed_literal_quote_can_use_numbered_capability_in_same_scope(self):
        import foreman_control as fc
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        scope=queue.scope_key(case,"head")
        prior="triage_"+fc.fingerprint("critic")[:12]
        self.t["foreman_decisions"]=[
            dict(scope="module:"+scope,action="draft_old",outcome="unverified"),
            dict(scope="module-triage-v1:"+scope,action=prior,outcome="unverified",
                 memory_identity="old",outcome_reason="No grounded executable recovery diagnosis: Exact visible candidate quote required")]
        new="triage_lines_"+fc.fingerprint("critic")[:12]
        def choose(b,state,t,actual_scope,evidence,options,*args,**kwargs):
            self.assertEqual(actual_scope,"module-triage-v1:"+scope)
            self.assertNotIn(prior,options)
            self.assertIn(new,options)
            return dict(action=new)
        with patch.object(fc,"choose",side_effect=choose):
            _,action=qa_lab.recover_obligation(self.b,self.s,self.t,case,serial,"module63:old:head",
                dict(modules={"product.mjs":BAD}),bundle(BAD),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(action,("triage","critic"))

    def test_numbered_source_triage_and_confirmation_use_same_actual_range(self):
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        packet=dict(task=case["task"],acceptance=case["check"],modules={"product.mjs":BAD})
        calls=[]
        def generate(cfg,prompt,packet,phase):
            self.assertTrue(packet["modules"]["product.mjs"].startswith("1: export"))
            calls.append(cfg.model)
            return json.dumps(dict(decision="source_gap",path="product.mjs",line_start=1,line_end=1,
                                   reason="Actual production constant does not satisfy the requested behavior"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,m:m):
            with self.assertRaises(qa_lab.SourceContractGap):
                qa_lab.triage_obligation(self.b,self.s,case,serial,"module63:old:head",packet,bundle(BAD),"dev",["qa","critic","other"],set(),Mock(),"critic")
        self.assertEqual(calls,["critic","other"])
        self.assertEqual(case["source_gap"]["quote"],BAD)

    def test_triage_corrects_invalid_quote_before_independent_source_confirmation(self):
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        packet=dict(task=case["task"],acceptance=case["check"],modules={"product.mjs":BAD})
        calls=[]
        def generate(cfg,prompt,packet,phase):
            calls.append(cfg.model)
            if packet.get("source_confirmation"):
                self.assertEqual(cfg.model,"other")
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote=BAD,reason="Actual source lacks the requested behavior"))
            if packet.get("diagnosis_correction"):
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote=BAD,reason="Actual source contradicts the obligation"))
            return json.dumps(dict(decision="source_gap",path="product.mjs",quote="Invented source line",reason="Unsubstantiated source concern"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,m:m):
            with self.assertRaises(qa_lab.SourceContractGap):
                qa_lab.triage_obligation(self.b,self.s,case,serial,"module63:old:head",packet,bundle(BAD),"dev",["qa","critic","other"],set(),Mock(),"critic")
        self.assertEqual(calls,["critic","critic","other"])
        self.assertEqual(case["source_gap"]["quote"],BAD)

    def test_missing_direct_test_import_requires_corrected_review(self):
        import module_suite
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        row=queue.submit(serial,"const p=await import('./missing.mjs'); return [];", "Measure second","qa","module63:old:head")
        queue.approve(row,"critic","Valid contract","dev")
        detail="Module error: TypeError: Failed to fetch dynamically imported module: https://preview.invalid/missing.mjs"
        queue.unverified(row,"baseline",detail)
        row["execution_review"]=dict(revision=row["revision"],failure=dict(phase="baseline",detail=detail),reviewer="other")
        calls=[]
        def generate(cfg,prompt,packet,phase):
            calls.append(cfg.model)
            self.assertEqual(packet["observed_import_failure"]["missing_path"],"missing.mjs")
            self.assertIn("product.mjs",packet["baseline_paths"])
            if packet.get("review_correction"):
                return json.dumps(dict(decision="reject",reason="Test imports missing.mjs which does not exist in baseline"))
            return APPROVE
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,m:m):
            module_suite.review_stalled_test(self.b,self.s,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(calls,["other","other"])
        self.assertEqual(row["status"],"DISPUTED")
        self.assertTrue(row["required"])
        self.assertIsNone(module_suite.import_failure_fact(row,["missing.mjs"]))

    def test_legacy_diagnosed_pass_is_not_silently_accepted(self):
        with self.assertRaises(qa_lab.ProductFailure):self.run_suite()
        case=self.t["module_suite"]["cases"][0]
        record=case["module_queue"]["tests"][-1]
        case["module_test"]["evidence"].pop("evidence_rules")
        case["lab_diagnosis"]=dict(revision="module63:old:head",status="test",reviewer="critic",reason="Old diagnosis",remaining=0)
        original=self.generate
        calls=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="qa_audit" and packet.get("task")=="first":
                self.assertNotIn(cfg.model,(record["author"],record["reviewer"],"dev"))
                calls.append(cfg.model)
                return json.dumps(dict(decision="incomplete",reason="The old test misses the required deterministic setup",test_quote=record["body"][:25]))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        with self.assertRaises(qa_lab.ProductFailure):self.run_suite()
        self.assertEqual(case["status"],"UNVERIFIED")
        self.assertTrue(record["protected"])
        self.assertEqual(record["status"],"DISPUTED")
        self.assertTrue(record["required"])
        self.assertNotIn("module_test",self.t)
        with self.assertRaises(qa_lab.ProductFailure):self.run_suite()
        self.assertEqual(len(calls),1)

    def test_adverse_proof_review_requires_literal_test_evidence(self):
        import module_suite
        with self.assertRaises(qa_lab.ProductFailure):self.run_suite()
        case=self.t["module_suite"]["cases"][0]
        record=case["module_queue"]["tests"][-1]
        case["lab_diagnosis"]=dict(revision=record["revision"],status="test",reviewer="critic",reason="Old diagnosis",remaining=0)
        def generate(cfg,prompt,packet,phase):
            return json.dumps(dict(decision="incomplete",reason="Unsupported adverse claim",test_quote="invented literal test quote"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,m:m):
            module_suite.recheck_legacy_proof(self.b,self.s,case,bundle(BAD),lambda:("index.html",bundle(BASE)),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(case["status"],"UNVERIFIED")
        self.assertEqual(record["status"],"VERIFIED_PASS")
        self.assertTrue(record["protected"])
        self.assertIn("ungrounded",case["detail"])

    def test_resume_disputed_proof_replaced_after_measured_independent_adjudication(self):
        import foreman_control as fc
        self.source=GOOD
        self.assertEqual(len(self.run_suite()),4)
        # Simulate paused stage with previous proof not yet accepted by the worker.
        self.t.pop("module_test")
        self.t.pop("module_tests")
        case=self.t["module_suite"]["cases"][1]
        old=case["module_queue"]["tests"][-1]
        case["lab_diagnosis"]=dict(revision=old["revision"],status="test",reviewer="critic",reason="Old diagnosis",remaining=0)
        case["legacy_evidence_review"]=dict(status="disputed",attempts=[dict(reviewer="other",decision="incomplete",reason="Original test needs corrected independent setup")])
        case["status"]="UNVERIFIED"
        self.b.manager="manager"
        self.b.repairs=4
        self.bodies["second"]+=" /* corrected setup */"
        self.events.clear()
        original=self.generate
        mapping=[]
        def generate(cfg,prompt,packet,phase):
            if phase=="arbitrate":
                self.assertEqual(packet["evidence"]["machine_failure"]["kind"],"module_proof_disputed")
                self.assertEqual(old["status"],"DISPUTED")
                self.assertTrue(old["required"])
                return json.dumps(dict(target="draft_"+fc.fingerprint("other")[:12],reason="Correct the test and retain the actual observation"))
            if packet.get("replacement_audit"):
                self.assertNotEqual(cfg.model,"other")
                self.assertEqual(old["status"],"DISPUTED")
                mapping.append(cfg.model)
                return json.dumps(dict(decision="complete",reason="Actual replacement independently verified",
                    rows=[dict(test_id=old["id"],old_name="second",decision="retain",new_name="second",reason="Preserves the original valid observation")]))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(len(self.run_suite()),4)
        self.assertEqual([x for x in self.events if x[0]=="execute"],[("execute","second"),("execute","second")])
        self.assertEqual(len(mapping),1)
        self.assertEqual(old["status"],"SUPERSEDED")
        self.assertTrue(old["protected"])
        self.assertEqual(old["candidate"]["second"]["actual"],1)
        self.assertEqual(old["superseded_by"],case["module_test"]["evidence"]["test_id"])
        self.assertEqual(self.t["foreman_decisions"][-1]["outcome"],"verified")

    def test_changed_candidate_reopens_disputed_obligation_not_old_budget(self):
        import foreman_control as fc
        self.source=GOOD
        self.assertEqual(len(self.run_suite()),4)
        self.t.pop("module_test")
        self.t.pop("module_tests")
        case=self.t["module_suite"]["cases"][1]
        serial=case["module_queue"]
        old=serial["tests"][-1]
        queue.dispute(serial,old,"other","dev","Original test requires independent correction",case.pop("module_test"))
        case["status"]="UNVERIFIED"
        scope=queue.scope_key(case,"head")
        history=[dict(scope=root+scope,incident=str(i),action=action,reason="Prior unsuccessful recovery",
                      manager="manager",outcome="unverified")
                 for root,action in (("module-dispute:","draft_"+fc.fingerprint("qa")[:12]),
                                     ("module-triage-v1:","triage_"+fc.fingerprint("critic")[:12]))
                 for i in range(fc.MAX_DECISIONS)]
        self.t["foreman_decisions"]=copy.deepcopy(history)
        self.s["workspace_checkpoint"]["candidate"]["body"]["diff"]="new candidate"
        self.b.manager="manager"
        self.b.repairs=4
        self.events.clear()
        original=self.generate
        quote=GOOD
        def generate(cfg,prompt,packet,phase):
            if phase=="arbitrate":
                self.assertEqual(packet["evidence"]["machine_failure"]["kind"],"module_proof_disputed")
                self.assertIn("triage_"+fc.fingerprint("critic")[:12],packet["choices"])
                prefix="source_" if getattr(self,"investigate_source",False) else "triage_"
                self.assertIn(prefix+fc.fingerprint("critic")[:12],packet["choices"])
                return json.dumps(dict(target=prefix+fc.fingerprint("critic")[:12],reason="Inspect current source before changing test"))
            if packet.get("source_investigation") or packet.get("recovery_triage") or packet.get("source_confirmation"):
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote=quote,reason="Constant does not implement the required seeded interface"))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        with self.assertRaises(qa_lab.SourceContractGap):self.run_suite()
        self.assertEqual(self.t["foreman_decisions"][:len(history)],history)
        decision=self.t["foreman_decisions"][-1]
        self.assertTrue(decision["scope"].startswith("module-triage-v1:"+scope+":candidate:"))
        self.assertEqual(decision["outcome"],"source_concern")
        self.assertEqual(case["recovery_legacy_revision"],old["revision"])
        self.assertTrue(old["required"])
        self.assertEqual(old["status"],"DISPUTED")
        self.assertEqual([x["status"] for x in self.t["module_suite"]["cases"]],["VERIFIED_PASS","UNVERIFIED","VERIFIED_PASS","VERIFIED_PASS"])
        self.assertFalse(any(x==("execute","second") for x in self.events))
        # Resume on exactly the same revision does not buy another scope.
        count=len(self.t["foreman_decisions"])
        with self.assertRaises(qa_lab.SourceContractGap):self.run_suite()
        self.assertEqual(len(self.t["foreman_decisions"]),count)

    def test_recovery_scope_is_stable_across_resume_and_candidate_revisit(self):
        import foreman_control as fc
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        old=serial["tests"][-1]
        old.update(status="DISPUTED",required=True,protected=True,dispute=dict(reason="Retained proof"))
        base="module-dispute:"+queue.scope_key(case,"head")
        self.t["foreman_decisions"]=[dict(scope=base,action="draft_"+fc.fingerprint("qa")[:12],outcome="unverified")]
        scopes=[]
        def choose(b,state,parent,scope,evidence,options,*args,**kwargs):
            scopes.append(scope)
            return None
        with patch("foreman_control.choose",side_effect=choose):
            for revision in (old["revision"],"new","new","another",old["revision"],"new"):
                qa_lab.recover_obligation(self.b,self.s,self.t,case,serial,revision,{},bundle(BAD),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(scopes[0],scopes[4])
        self.assertEqual(scopes[1],scopes[2])
        self.assertEqual(scopes[1],scopes[5])
        self.assertEqual(len(set(scopes)),3)
        self.assertTrue(scopes[1].startswith("module-triage-v1:"))
        self.assertIn(":candidate:",scopes[1])

    def test_diagnosed_proof_transport_handoff_keeps_independence(self):
        import module_suite
        with self.assertRaises(qa_lab.ProductFailure):self.run_suite()
        case=self.t["module_suite"]["cases"][0]
        record=case["module_queue"]["tests"][-1]
        case["module_test"]["evidence"].pop("evidence_rules",None)
        case["lab_diagnosis"]=dict(revision=record["revision"],status="test",reviewer="critic",reason="Old diagnosis",remaining=0)
        calls=[]
        unavailable=set()
        def generate(cfg,prompt,packet,phase):
            calls.append(cfg.model)
            self.assertNotIn(cfg.model,(record["author"],record["reviewer"],record["approval"]["reviewer"],"dev"))
            if cfg.model=="other":raise httpx.ReadTimeout("audit transport timed out")
            return json.dumps(dict(decision="complete",reason="Complete independently reviewed observations"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,m:m),patch("delegation.local",return_value=True):
            module_suite.recheck_legacy_proof(self.b,self.s,case,bundle(BAD),lambda:("index.html",bundle(BASE)),"dev",["qa","critic","other","spare"],unavailable,Mock())
        self.assertEqual(calls,["other","spare"])
        self.assertIn("other",unavailable)
        self.assertEqual(case["status"],"VERIFIED_PASS")
        self.assertEqual(case["legacy_evidence_review"]["attempts"][-1]["reviewer"],"spare")
        self.assertTrue(record["required"])

    def test_replacement_cannot_drop_or_weaken_retained_observation(self):
        old=dict(id="old",status="DISPUTED",contract={"n":2},protected=True,required=True)
        new=dict(id="new",status="VERIFIED_PASS",contract={"n":1},protected=True,author="qa",reviewer="critic")
        ledger=dict(tests=[old,new])
        with self.assertRaisesRegex(ValueError,"exactly one"):
            queue.supersede(ledger,new,[],"other")
        with self.assertRaisesRegex(ValueError,"changed expectation"):
            queue.supersede(ledger,new,[dict(test_id="old",old_name="n",decision="retain",new_name="n")],"other")
        self.assertEqual(old["status"],"DISPUTED")
        self.assertTrue(old["required"])

    def test_stalled_approved_test_requires_independent_rejection_not_timeout(self):
        import module_suite
        case=self.seed_rejections("second")
        serial=case["module_queue"]
        row=queue.submit(serial,BODIES["second"],"Measure second","qa","module63:old:head")
        queue.approve(row,"critic","Valid contract","dev")
        queue.unverified(row,"baseline","Browser time budget exceeded")
        self.source=GOOD
        cfg=self.b
        def generate(cfg,prompt,packet,phase):
            self.assertEqual(cfg.model,"other")
            self.assertEqual(packet["execution_error"],"Browser time budget exceeded")
            return APPROVE
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=generate)),patch("delegation.available",side_effect=lambda b,s,m:m):
            module_suite.review_stalled_test(cfg,self.s,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(row["status"],"UNVERIFIED")
        self.assertIs(queue.active(serial),row)
        self.assertEqual(row["execution_review"]["reviewer"],"other")
        row.pop("execution_review")
        def reject_test(cfg,prompt,packet,phase):
            return json.dumps(dict(decision="reject",reason="Independent review identifies incorrect test setup"))
        with patch.dict("sys.modules",developer=SimpleNamespace(generate=reject_test)),patch("delegation.available",side_effect=lambda b,s,m:m):
            module_suite.review_stalled_test(cfg,self.s,case,bundle(GOOD),lambda:("index.html",bundle(BASE)),"dev",["qa","critic","other"],set(),Mock())
        self.assertEqual(row["status"],"DISPUTED")
        self.assertTrue(row["required"])
        self.assertIsNone(queue.active(serial))
        self.assertNotIn("source_gap",case)

    def test_repeated_diagnosis_cannot_route_unsupported_source_claim(self):
        self.source=GOOD
        case=self.seed_rejections("second")
        original=self.generate
        def generate(cfg,prompt,packet,phase):
            if packet.get("rejection_diagnosis"):
                return json.dumps(dict(decision="source_gap",path="product.mjs",quote="nonexistent source quote",reason="Invented source concern"))
            return original(cfg,prompt,packet,phase)
        self.generate=generate
        self.assertEqual(self.run_suite(),[])
        self.assertNotIn("source_gap",case)
        self.assertIn("exact visible candidate quote",case["detail"])
        self.assertNotIn(("execute","second"),self.events)

    def test_long_source_keeps_changed_center_instead_of_only_edges(self):
        old="export const header = 1;\n"+"// context line padding for source\n"*400+"export const value = 0;\n"+"// more source padding\n"*400
        new=old.replace("value = 0","value = 1")
        window=qa_lab.source_window(new,old,2400)
        self.assertIn("export const value = 1;",window)
        self.assertIn("export const header",window)
        self.assertIn("source omitted",window)
        self.assertLessEqual(len(window),2400)

    def test_outer_wrapper_normalization(self):
        body=BODIES["first"]
        self.assertEqual(qa_lab.normalize_body("async function measure() {\n"+body+"\n};"),body)
        self.assertEqual(qa_lab.normalize_body(body),body)
        qa_lab.validate_program(body)
        with self.assertRaisesRegex(ValueError,"never declare measure"):
            qa_lab.validate_program("async function measure() {"+body+"}")

if __name__=="__main__":unittest.main()
