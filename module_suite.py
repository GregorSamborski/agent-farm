"""One independently reviewed obligation at a time; all results before repair."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
import httpx
import recovery
import module_test_queue as queue


class Obligation(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:str=Field(min_length=3,max_length=100)
    check:str=Field(min_length=8,max_length=700)
    kind:Literal["change","preserve"]


class ModulePlan(BaseModel):
    model_config=ConfigDict(extra="forbid")
    cases:list[Obligation]=Field(min_length=1,max_length=6)


class BaselineReference(BaseModel):
    model_config=ConfigDict(extra="forbid")
    path:str=Field(default="",max_length=300)
    line:int=Field(default=0,ge=0)
    absent:bool=False


class CaseReview(BaseModel):
    model_config=ConfigDict(extra="forbid")
    case:int=Field(ge=1,le=10)
    evidence_id:str=Field(default="",max_length=16)
    decision:Literal["keep","revise","drop"]
    reason:str=Field(min_length=12,max_length=350)
    baseline:BaselineReference=Field(default_factory=BaselineReference)


class PlanReview(BaseModel):
    model_config=ConfigDict(extra="forbid")
    cases:list[CaseReview]=Field(min_length=1,max_length=10)
    missing:list[str]=Field(max_length=6)


class PlanChallenge(BaseModel):
    model_config=ConfigDict(extra="forbid")
    evidence_id:str=Field(default="",max_length=16)
    decision:Literal["keep","repair_test","reclassify","unsure"]
    reason:str=Field(min_length=12,max_length=450)
    baseline:BaselineReference=Field(default_factory=BaselineReference)


def plan_sources(bundle,prior,priority,outputs):
    """Use actual accepted and staged module inventories and bounded source excerpts."""
    import qa_lab
    modules=lambda files:[p for p in files if p.endswith((".js",".mjs"))]
    paths=sorted(dict.fromkeys([*modules(bundle),*modules(prior)]),
                 key=lambda p:(p not in priority,p not in outputs,p in bundle and p in prior and bundle[p]==prior[p]))[:4]
    excerpts={}
    for side,files,other in (("baseline",prior,bundle),("candidate",bundle,prior)):
        excerpts[side]={p:qa_lab.source_window(qa_lab.module_source(files,p),
                      qa_lab.module_source(other,p) if p in other else None,2400)
                      for p in paths if p in files}
    numbered=lambda side:{p:"\n".join(f"{i}: {line}" for i,line in enumerate(code.split("\n"),1))
                          for p,code in excerpts[side].items()}
    packet=dict(baseline_modules=numbered("baseline"),candidate_modules=numbered("candidate"),
                baseline_paths=modules(prior),candidate_paths=modules(bundle),
                baseline_reference_rule="Cite baseline {path,line,absent:false} using a nonempty numbered excerpt line. "
                "Only for a genuinely new candidate module absent from the complete accepted inventory use {path,line:0,absent:true}. "
                "Omitted regions or absent excerpts are not proof of missing behavior.")
    packet["baseline_modules"],refs=qa_lab.source_options(excerpts["baseline"],"B")
    packet["new_modules"]={"N"+str(i):p for i,p in enumerate(modules(bundle),1) if p not in prior}
    packet["baseline_ids"]=[*refs,*packet["new_modules"]]
    packet["baseline_reference_rule"]="Select evidence_id from bracketed B blocks in baseline_modules. N identifiers only for genuinely new modules in change cases. Empty for no evidence. Omitted code proves nothing."
    return packet,excerpts["baseline"]


def baseline_evidence(ref,kind,excerpts,prior,bundle,evidence_id=""):
    """A model chooses evidence; the worker resolves and validates it."""
    import qa_lab
    if evidence_id:
        block=qa_lab.source_options(excerpts,"B")[1].get(evidence_id)
        if block:
            path,start,end,quote=block
            if path not in prior or quote not in qa_lab.module_source(prior,path):
                raise ValueError("Block missing from accepted source")
            return dict(path=path,line=start,line_end=end,quote=quote,evidence_id=evidence_id)
        paths=[p for p in bundle if p.endswith((".js",".mjs"))]
        ref=BaselineReference(path=next((p for i,p in enumerate(paths,1) if evidence_id=="N"+str(i)),""),absent=True)
    if ref.absent:
        if kind=="change" and ref.line==0 and ref.path in bundle and ref.path not in prior and ref.path.endswith((".js",".mjs")):
            return dict(path=ref.path,absent=True)
        raise ValueError("Invalid absent baseline module claim: "+ref.path)
    lines=excerpts.get(ref.path,"").split("\n")
    if not ref.path in prior or not 1<=ref.line<=len(lines):
        raise ValueError("Baseline reference must identify a visible source line")
    line=lines[ref.line-1]
    if (len(line.strip())<3 or "[..." in line or "[redacted]" in line
            or line not in qa_lab.module_source(prior,ref.path)):
        raise ValueError("Baseline reference does not identify actual source")
    return dict(path=ref.path,line=ref.line,quote=line[:500])


def challenge_plan(b,state,plan,case,bundle,baseline,owner,local,unavailable,progress,attempted):
    """Revisit one baseline assumption, not the approved obligation or its proofs."""
    import qa_lab,developer as d,delegation
    head=state.get("workspace_head","")
    serial=case.get("module_queue")
    if (not head or case.get("module_test") or case["status"] in ("VERIFIED_PASS","VERIFIED_FAIL")
            or case.get("source_gap") or not serial or serial.get("key")!=queue.scope_key(case,head) or queue.active(serial)
            or any(r.get("protected") or r.get("contract") or r.get("baseline") or r.get("candidate")
                   or r.get("dispute",{}).get("proof") for r in queue.disputed(serial))
            or any(r.get("protected") for r in serial["tests"])
            or case.get("plan_challenge",{}).get("head")==head or id(case) in attempted):
        return False
    kind=case["obligation"]
    reason=qa_lab.BASELINE_CLASSIFICATION_ERRORS[kind]
    record=next((r for r in reversed(serial["tests"])
                 if r["status"]=="REJECTED" and r.get("failure_phase")=="comparison"
                 and r.get("result_reason")==reason and r["revision"].endswith(":"+head)
                 and r.get("baseline") and r.get("candidate") and queue.approved(r,owner)
                 and qa_lab.matches(r["candidate"],qa_lab.expected(r["baseline"]))
                 and bool(qa_lab.failures(r["baseline"]))==(kind=="preserve")
                 and any(x["actual"] is not None for x in r["candidate"].values())),None)
    if not record:return False
    attempted.add(id(case))
    opposite="change" if kind=="preserve" else "preserve"
    try:
        prior=baseline()[1]
        packet,excerpts=plan_sources(bundle,prior,case["check"]+" "+record["body"],{})
        packet.update(plan_challenge=True,task=case["task"],acceptance=case["check"],stage_contract=case.get("stage_contract"),
                      approved_kind=kind,proposed_kind=opposite,previous_plan_reviewer=plan.get("reviewer"),
                      test=record["body"],baseline_observations=record["baseline"],candidate_observations=record["candidate"],
                      measured_revision=record["revision"],current_revision=plan["revision"],comparison_rejection=reason)
        def ask(actor):
            progress("QA · reviewing contradicted baseline assumption",actor,"Reviewer")
            def request():return d.generate(qa_lab.local_config(b,actor,"reviewer"),
                "Independently challenge ONLY the approved preservation/change classification, never the acceptance requirement. "
                "Inspect the actual accepted and current source, exact test and paired measured observations. Older candidate measurements are historical. "
                "Choose repair_test for a faulty setup, new representation of old behavior or assertions outside this one obligation. Give concrete executable correction steps in reason. Probe imports resolve from the bundle root. Keep means no correction. Never require future stages. "
                "Reclassify only if the original stage contract and real accepted source demonstrate the opposite classification, not just because a test failed. "
                "For reclassify cite an actual baseline reference as instructed. If the evidence is insufficient return unsure. "
                "No product approval, no discarded obligation and no change of expected values.",packet,"qa_test_review")
            def validate(raw):
                verdict=PlanChallenge.model_validate_json(raw)
                evidence=baseline_evidence(verdict.baseline,opposite,excerpts,prior,bundle,verdict.evidence_id) if verdict.decision=="reclassify" else None
                return verdict,evidence
            def correction(raw,error):
                packet["correction"]="Reclassification requires a valid baseline evidence_id. Select the supporting block or return unsure. "+recovery.clean(error)[:160]
                return request
            return recovery.validated_call(request,validate,correction)
        critic,(verdict,evidence)=delegation.independent_call(b,state,local,
            (owner,record["author"],record["approval"]["reviewer"],plan.get("author")),
            unavailable,"qa_plan_challenge",ask)
    except (ValueError,RuntimeError,httpx.HTTPError) as exc:
        state["log"].append("QA module plan · challenge unavailable · "+recovery.clean(exc)[:180])
        return False
    finding=dict(head=head,reviewer=critic,decision=verdict.decision,reason=recovery.clean(verdict.reason),
                 before=kind,proposed=opposite,source=evidence,test_id=record["id"],measured_revision=record["revision"])
    case["plan_challenge"]=finding
    if verdict.decision=="repair_test":
        revision="module63:"+plan["revision"]+":"+head
        finding["previous_diagnosis"]=case.get("lab_diagnosis")
        case["lab_diagnosis"]=dict(status="test",revision=revision,remaining=1,reviewer=critic,
                                   reason=finding["reason"],rejected_ids=[record["id"]])
        state["log"].append("QA module plan · one focused test correction · "+case["task"]+" · "+finding["reason"])
        return True
    if verdict.decision=="reclassify" and kind=="change" and not any(c is not case and c["obligation"]=="change" for c in plan["cases"]):
        finding["blocked"]="Cannot remove the final required change obligation"
    if verdict.decision!="reclassify" or finding.get("blocked"):
        state["log"].append("QA module plan · assumption retained · "+case["task"]+" · "+finding.get("blocked",finding["reason"]))
        return False
    # Retain the rejected evidence verbatim. Reopen this exact program for the
    # ordinary independent approval, pair measurement and audit, not a pass.
    import copy
    finding["rejected_measurement"]=copy.deepcopy(record)
    finding["previous_diagnosis"]=case.pop("lab_diagnosis",None)
    finding["previous_history"]=case.pop("lab_history",None)
    case.update(obligation=opposite,status="PENDING",detail="Baseline assumption corrected; test requires fresh verification")
    for x in plan.get("proposal",[]):
        if x["name"]==case["task"] and x["check"]==case["check"]:x["kind"]=opposite
    for field in ("approval","baseline","candidate","result_reason","failure_phase"):
        record.pop(field,None)
    record.update(status="PENDING_REVIEW",required=False)
    state["log"].append("QA module plan · reclassified "+case["task"]+" · "+kind+" to "+opposite+" · "+critic+" · "+finding["reason"])
    return True


def retained_correction(case,head,revision):
    """One correction for a measured rejection after a retained classification."""
    import qa_lab
    finding=case.get("plan_challenge",{})
    serial=case.get("module_queue")
    if (finding.get("decision")!="keep" or finding.get("head")!=head or finding.get("correction_issued")
            or not serial or serial.get("key")!=queue.scope_key(case,head) or queue.active(serial)
            or any(r.get("protected") or r.get("contract") for r in serial["tests"])):return False
    record=next((r for r in reversed(serial["tests"]) if r["id"]==finding.get("test_id")
                 and r["revision"]==finding.get("measured_revision")==revision and r["status"]=="REJECTED"
                 and r.get("failure_phase")=="comparison" and r.get("baseline") and r.get("candidate")),None)
    if not record:return False
    finding["correction_issued"]=revision
    finding["previous_diagnosis"]=case.get("lab_diagnosis")
    case["lab_diagnosis"]=dict(status="test",revision=revision,remaining=1,reviewer=finding["reviewer"],
        reason="Keep the approved category. Repair only the measured test. Compare the real returned values with the collection being inspected. "
               "Remove unrelated future-stage checks. Keep every relevant expected value. Baseline mismatches: "+
               str(qa_lab.failures(record["baseline"])[:12])+" Candidate mismatches: "+str(qa_lab.failures(record["candidate"])[:12]),
        rejected_ids=[record["id"]])
    return True


class ObservationDecision(BaseModel):
    model_config=ConfigDict(extra="forbid")
    test_id:str=Field(min_length=12,max_length=64)
    old_name:str=Field(min_length=1,max_length=96)
    decision:Literal["retain","invalid"]
    new_name:str=Field(default="",max_length=96)
    reason:str=Field(min_length=12,max_length=350)


class EvidenceAudit(BaseModel):
    model_config=ConfigDict(extra="forbid")
    decision:Literal["complete","incomplete","defect"]
    reason:str=Field(min_length=5,max_length=450)
    test_block_id:str=Field(default="",max_length=16)
    classification_supported:bool|None=None
    test_quote:str=Field(default="",max_length=400)


class ReplacementAudit(EvidenceAudit):
    rows:list[ObservationDecision]=Field(max_length=576)



def review_packet(case,bundle,baseline,record):
    import qa_lab
    prior=baseline()[1] if case["obligation"]=="preserve" or case.get("plan_challenge") else {}
    paths=sorted((p for p in bundle if p.endswith((".js",".mjs"))),
                 key=lambda p:p not in record["body"]+" "+case["check"])[:4]
    modules={p:qa_lab.source_window(qa_lab.module_source(bundle,p),qa_lab.module_source(prior,p) if p in prior else None,2400)
             for p in paths}
    return dict(task=case["task"],acceptance=case["check"],obligation=case["obligation"],modules=modules,
                module_paths=list(bundle),baseline_paths=list(prior),test=record["body"],
                baseline_observations=record.get("baseline"),observations=record.get("candidate"),
                baseline_modules={p:qa_lab.source_window(qa_lab.module_source(prior,p),None,1200) for p in paths if p in prior})


def independent_critic(b,state,record,owner,local,unavailable):
    import delegation
    return next((m for m in delegation.available(b,state,local) if m not in unavailable
                 and m not in (owner,record["author"],record.get("reviewer"),record.get("approval",{}).get("reviewer"))),None)


def open_dispute(state,case,record,critic,owner,reason):
    serial=case["module_queue"]
    queue.dispute(serial,record,critic,owner,reason,case.get("module_test"))
    case.pop("module_test",None)
    case.pop("legacy_evidence_review",None)
    case.update(status="UNVERIFIED",detail="Independent test dispute: "+recovery.clean(reason)[:200])
    state["log"].append("QA module · DISPUTED · "+record["id"][:12]+" · "+case["detail"])


def recheck_legacy_proof(b,state,case,bundle,baseline,owner,local,unavailable,progress):
    """Review diagnosed evidence on unfinished stages, including new recovery proofs."""
    import qa_lab,developer as d,delegation,external_models
    proof=case.get("module_test",{}).get("evidence",{})
    serial=case.get("module_queue",{"tests":[]})
    challenge=case.get("plan_challenge",{})
    changed=challenge.get("decision")=="reclassify" and not challenge.get("blocked")
    if not proof or proof.get("evidence_rules")==75 or not (changed or case.get("lab_diagnosis") or queue.disputed(serial)):return
    revision="module63:"+state["workspace_checkpoint"]["candidate"]["body"]["diff"]+":"+state.get("workspace_head","")
    record=next((r for r in reversed(serial["tests"]) if r["id"]==proof.get("test_id")
                 and r["revision"]==revision and r["status"]=="VERIFIED_PASS" and r.get("required")),None)
    case["status"]="UNVERIFIED"
    case["detail"]="Diagnosed proof requires independent evidence re-review"
    if not record:
        case["detail"]="No required passing measurement for current revision"
        return
    review=case.setdefault("legacy_evidence_review",{"attempts":[]})
    if review.get("status")=="disputed":
        old=next((r for r in reversed(review["attempts"]) if r["decision"]!="complete"),None)
        if old and old["reviewer"] not in (owner,record["author"],record.get("reviewer"),record.get("approval",{}).get("reviewer")):
            open_dispute(state,case,record,old["reviewer"],owner,old["reason"])
        return
    critic=independent_critic(b,state,record,owner,local,unavailable)
    if not critic:
        case["detail"]+="; no eligible independent local auditor (author, approver, auditor and product owner excluded)"
        return
    try:
        packet=review_packet(case,bundle,baseline,record)
        body=record["body"]
        blocks={"T"+str(i//300+1):body[i:min(i+360,len(body))] for i in range(0,len(body),300)
                if len(body[i:i+360].strip())>=16}
        packet["test_blocks"]=blocks
        if changed:
            packet["classification_review"]={k:challenge.get(k) for k in ("before","proposed","source","reason")}
            packet["stage_contract"]=case.get("stage_contract")
        packet.update(evidence_recheck=True,previous_review=proof.get("reason"),
                      baseline_failed=qa_lab.failures(record.get("baseline",{})),
                      candidate_failed=qa_lab.failures(record.get("candidate",{})),
                      disputed_proofs=[dict(test_id=r["id"],test=recovery.clip(r["body"],900),reason=r["dispute"]["reason"],contract=r.get("contract")) for r in queue.disputed(serial)])
        replacement=bool(queue.disputed(serial))
        if replacement:packet["replacement_audit"]=True
        schema=ReplacementAudit if replacement else EvidenceAudit
        def ask(actor):
            progress("QA · independently rechecking diagnosed proof",actor,"Reviewer")
            return schema.model_validate_json(d.generate(qa_lab.local_config(b,actor,"reviewer"),
            "Independently audit the existing test and recorded observations against ONLY this obligation. "
            "Reject incomplete or unrelated coverage, guessed expectations, and required deterministic inputs not actually used by production. "
            "For adverse verdicts select test_block_id from test_blocks identifying the actual defect. For complete use empty test_block_id. If classification_review exists, independently assess whether the cited baseline source directly supports the category change under the original contract. Set classification_supported true only for relevant evidence. A label added to unchanged behavior or unrelated configuration is insufficient. Check the actual complete test body: distinguish a seed or random override that exists from one absent or not consumed by production. For preservation do not require new APIs on baseline. "
            "If replacing disputed proof, verify that it addresses the documented gap and retains valid observations and independent expectations within the unchanged obligation. "
            "For replacement_audit, provide rows: one decision for each old contract observation from each disputed test, using exact test_id and old_name. Retain valid observations by mapping to new_name with the SAME expected value. Mark invalid only for a specific flaw or out-of-scope requirement and explain why. Include [] if no prior contract. "
            "Do not invent observed results or infer absence from omitted source. Complete only with real coverage and matching observations.",
            packet,"qa_audit"))
        critic,result=delegation.independent_call(b,state,local,
            (owner,record["author"],record.get("reviewer"),record.get("approval",{}).get("reviewer"),challenge.get("reviewer") if changed else None),
            unavailable,"qa_audit",ask)
    except (ValueError,RuntimeError,httpx.HTTPError) as exc:
        case["detail"]+=": "+recovery.clean(exc)[:180]
        return
    if changed:
        challenge["relevance_review"]=dict(reviewer=critic,supported=result.classification_supported,reason=recovery.clean(result.reason))
        if result.decision=="complete" and result.classification_supported is not True:
            case["detail"]="Classification evidence not confirmed: "+recovery.clean(result.reason)[:240]
            return
    if result.decision=="complete" and record.get("baseline") and record.get("candidate") and not qa_lab.failures(record["candidate"]):
        try:
            queue.supersede(serial,record,[r.model_dump() for r in result.rows] if replacement else [],critic)
        except ValueError as exc:
            case["detail"]="Replacement evidence mapping incomplete: "+str(exc)
            return
        review["status"]="approved"
        review["attempts"].append(dict(reviewer=critic,decision=result.decision,reason=recovery.clean(result.reason)))
        proof["evidence_rules"]=75
        case.update(status="VERIFIED_PASS",detail=proof["reason"])
    elif result.decision!="complete":
        if result.test_block_id:result.test_quote=blocks.get(result.test_block_id,"")
        if len(result.test_quote.strip())<16 or result.test_quote not in record["body"]:
            case["detail"]="Adverse proof review ungrounded: exact test quote required"
            return
        open_dispute(state,case,record,critic,owner,result.reason)
        record["dispute"]["test_quote"]=result.test_quote
    else:
        case["detail"]="Diagnosed proof lacks valid recorded observations"


def import_failure_fact(record,paths):
    """Report a concrete missing path from the offline renderer, not a diagnosis."""
    import re
    from urllib.parse import unquote,urlsplit
    detail=record.get("result_reason") or ""
    match=re.search(r"Failed to fetch dynamically imported module: (https://preview\.invalid/[^\s]+)",detail)
    if not match:return None
    path=unquote(urlsplit(match.group(1)).path).lstrip("/")
    if not path or path in paths:return None
    # The failing URL may originate from a transitive production import.
    # Only flag a direct literal test import when one is actually present.
    direct=re.search(r"""\bimport\s*\(\s*(['"])(?:\./|/)?"""+re.escape(path)+r"""\1\s*\)""",record["body"])
    return dict(missing_path=path,revision=record.get("failure_phase"),
                direct_test_import=direct.group(0) if direct else None)


def review_stalled_test(b,state,case,bundle,baseline,owner,local,unavailable,progress):
    """A retained execution failure is not itself a bad test or a product failure."""
    import qa_lab,developer as d,delegation,external_models
    serial=case.get("module_queue",{"tests":[]})
    record=queue.active(serial)
    if not record or record["status"]!="UNVERIFIED" or record.get("failure_phase") not in ("baseline","candidate") or not record.get("required"):return
    revision="module63:"+state["workspace_checkpoint"]["candidate"]["body"]["diff"]+":"+state.get("workspace_head","")
    if record["revision"]!=revision:return
    failure=dict(phase=record.get("failure_phase"),detail=record.get("result_reason"))
    previous=record.get("execution_review",{})
    if previous.get("revision")==revision and previous.get("failure")==failure and previous.get("rules")==77:return
    critic=independent_critic(b,state,record,owner,local,unavailable)
    if not critic:return
    try:
        packet=review_packet(case,bundle,baseline,record)
        packet["execution_error"]=record.get("result_reason")
        if record.get("failure_phase")=="baseline" and not packet["baseline_paths"]:
            packet["baseline_paths"]=list(baseline()[1])
        fact=import_failure_fact(record,packet["baseline_paths"] if record.get("failure_phase")=="baseline" else packet["module_paths"])
        if fact:packet["observed_import_failure"]=fact
        progress("QA · reviewing stalled approved test",critic,"Reviewer")
        instruction=(
            "Review the retained test against ONLY this obligation and the actual available module paths and source. "
            "A timeout or unavailable execution alone does not invalidate a test. Reject only for a concrete independent test defect (wrong import, unrelated criteria, incorrect setup, invalid expectation). "
            "Check the reported failing URL against the actual executed revision inventory. If observed_import_failure.direct_test_import is present, the test itself imports a path absent from that revision: explain the concrete test error. Do not approve it as executable or infer a product defect from this error alone. "
            "A transitive missing import alone does not prove a test defect. Otherwise approve to retain the exact test for retry. Do not approve product results or infer a product defect from timeout.")
        cfg=qa_lab.local_config(b,critic,"reviewer")
        def validate(raw):
            verdict=qa_lab.DraftReview.model_validate_json(raw)
            if verdict.decision=="approve" and fact and fact["direct_test_import"]:
                raise ValueError("Approval contradicts observed missing direct test import: "+fact["direct_test_import"])
            return verdict
        result=recovery.validated_call(lambda:d.generate(cfg,instruction,packet,"qa_test_review"),validate,
            lambda raw,error:lambda:d.generate(cfg,instruction,dict(packet,review_correction=recovery.clean(error)),"qa_test_review"))
        if result.decision=="reject":
            open_dispute(state,case,record,critic,owner,result.reason)
        elif result.decision=="approve":
            record["execution_review"]=dict(revision=record["revision"],failure=failure,reviewer=critic,reason=recovery.clean(result.reason),rules=77)
    except (ValueError,RuntimeError,httpx.HTTPError) as exc:
        if isinstance(exc,external_models.ProviderFailure):delegation.suspend(state,exc)
        if isinstance(exc,(httpx.TimeoutException,httpx.NetworkError,external_models.ProviderFailure)):delegation.transport_failure(state,critic,exc,"qa_review",unavailable)
        state["log"].append("QA module · stalled test review unavailable · "+recovery.clean(exc)[:180])



def run(b,state,t,bundle,entry,reads,outputs,baseline,progress):
    import qa_lab,developer as d,delegation,workspace_subtasks,external_models
    head=state.get("workspace_head","")
    key=queue.scope_key(t,head)
    plan=t.get("module_suite")
    if not plan or plan.get("key")!=key:
        plan=dict(key=key,status="PENDING_PLAN",cases=[],rejected=[])
        t["module_suite"]=plan
    candidate=state["workspace_checkpoint"]["candidate"]["body"]
    owner=candidate.get("actor") or t.get("owner")
    revision=candidate["diff"]
    local=qa_lab.local_pool(b,state)
    unavailable=set()
    packet=dict(task=t["task"],acceptance=t["check"],user_contract=t.get("user_contract"),
                rejected=plan["rejected"][-4:], previous_test_rejections=t.get("module_queue",{}).get("rejected",[])[-4:])
    if plan["status"]!="APPROVED":
        try:
            prior=baseline()[1]
            sources,excerpts=plan_sources(bundle,prior,t["task"]+" "+t["check"],outputs)
            packet.update(sources)
            # At most two planning/review rounds per visit. Never bypass coverage.
            for attempt in range(2):
                kept=plan.get("kept",[])
                if not plan.get("proposal"):
                    authors=qa_lab.author_order(local,owner,[],None,None)
                    if kept:
                        authors=[m for m in authors if m==plan.get("author")]
                    elif plan.get("author") in authors and plan["rejected"]:
                        authors=[m for m in authors if m!=plan["author"]]+[plan["author"]]
                    if not authors:raise ValueError("No independent local test plan reviewer")
                    author=authors[0]
                    progress("QA · planning focused module checks",author,"QA")
                    proposal=ModulePlan.model_validate_json(d.generate(qa_lab.local_config(b,author,"qa_model"),
                        "Plan normally 2 to 4 distinct behavioral obligations, maximum 6 only when necessary. No code or implementation-specific helpers. "
                        "Cover every explicit boundary and deterministic requirement. Use preserve for behavior already required on baseline, including unchanged counts; "
                        "change only for new behavior that must fail on baseline. Compare actual accepted and candidate source, not names or assumptions. Do not invent requirements or duplicate seeded checks. "
                        "If kept is nonempty, list ONLY replacements for rejected cases and missing obligations, never repeat kept cases.",
                        dict(packet,rejected=plan["rejected"][-3:],kept=kept,missing=plan.get("missing",[])),"qa_module_plan"))
                    draft=kept+proposal.model_dump()["cases"]
                    if len(draft)>6:raise ValueError("Use at most six focused behavioral obligations")
                    if not any(x["kind"]=="change" for x in draft):raise ValueError("Test plan needs a change obligation")
                    if len({x["name"].strip().casefold() for x in draft})!=len(draft):raise ValueError("Duplicate test obligation")
                    if any(row["proposal"]==draft for row in plan["rejected"]):
                        raise ValueError("Identical rejected test plan; address previous review")
                    plan.update(proposal=draft,author=author,status="PENDING_REVIEW")
                critics=[m for m in local if m not in (plan["author"],owner) and m not in unavailable]
                if not critics:raise ValueError("No independent local test plan reviewer")
                if plan.get("bad_reviewer") in critics and len(critics)>1:
                    critics=[m for m in critics if m!=plan["bad_reviewer"]]+[plan["bad_reviewer"]]
                critic=critics[0]
                progress("QA · reviewing focused test plan",critic,"Reviewer")
                sources,excerpts=plan_sources(bundle,prior,t["task"]+" "+t["check"]+" "+str(plan["proposal"]),outputs)
                packet.update(sources)
                try:
                    review=PlanReview.model_validate_json(d.generate(qa_lab.local_config(b,critic,"reviewer"),
                        "Review each numbered obligation separately: keep if valid, revise for a concrete defect, drop only if invented or redundant. "
                        "Return exactly one decision per 1-based case number, with a specific reason. List exact uncovered stage requirements in missing, or [] if none. "
                        "Do not reject the entire plan with a generic statement. Compare each classification to actual accepted source: preserve already-required behavior, change genuinely new behavior. For every keep provide a baseline reference following baseline_reference_rule and explain how it grounds the classification. If source is insufficient, revise with the concrete uncertainty. "
                        "Coverage must include the complete stage; this is not approval of implementation or execution.",
                        dict(packet,proposal=plan["proposal"],plan_review=True),"qa_test_review"))
                    ids=[x.case for x in review.cases]
                    if sorted(ids)!=list(range(1,len(plan["proposal"])+1)):
                        raise ValueError("Plan review must address every obligation exactly once")
                    if any(len(x.strip())<12 for x in review.missing):
                        raise ValueError("Specify the missing requirement")
                    grounded={x.case:baseline_evidence(x.baseline,plan["proposal"][x.case-1]["kind"],excerpts,prior,bundle,x.evidence_id)
                              for x in review.cases if x.decision=="keep"}
                except (httpx.TimeoutException,httpx.NetworkError) as exc:
                    delegation.transport_failure(state,critic,exc,"qa_review",unavailable)
                    plan["bad_reviewer"]=critic
                    state["log"].append("QA module plan · "+critic+" unavailable for remaining stage test pass")
                    if attempt==0 and any(m not in unavailable and m not in (plan["author"],owner) for m in local):continue
                    raise
                except ValueError:
                    plan["bad_reviewer"]=critic
                    if attempt==0:continue
                    raise
                plan.pop("bad_reviewer",None)
                kept=[plan["proposal"][x.case-1] for x in review.cases if x.decision=="keep"]
                plan["source_review"]=[dict(obligation=plan["proposal"][x.case-1]["name"],kind=plan["proposal"][x.case-1]["kind"],reason=recovery.clean(x.reason),
                                            baseline=grounded[x.case],reviewer=critic) for x in review.cases if x.decision=="keep"]
                problems=[dict(case=plan["proposal"][x.case-1],decision=x.decision,reason=x.reason)
                          for x in review.cases if x.decision!="keep"]
                if problems or review.missing:
                    rejected=plan.pop("proposal")
                    reason="; ".join([x["reason"] for x in problems]+review.missing)
                    plan["rejected"].append(dict(proposal=rejected,reason=reason,problems=problems,missing=review.missing))
                    del plan["rejected"][:-10]
                    plan.update(status="PENDING_PLAN",kept=kept,missing=review.missing)
                    # A dropped redundant case needs no replacement if coverage is complete.
                    if kept and not review.missing and all(x["decision"]=="drop" for x in problems) and any(x["kind"]=="change" for x in kept):
                        plan["proposal"]=kept
                    else:
                        if attempt==0:continue
                        raise ValueError(reason)
                if not any(x["kind"]=="change" for x in plan["proposal"]):
                    raise ValueError("Reviewed test plan needs a change obligation")
                plan.update(status="APPROVED",reviewer=critic,reason="All obligations reviewed; full coverage",cases=[
                    dict(task=x["name"],check=x["check"],obligation=x["kind"],stage_contract=t["task"]+"\n"+t["check"],
                         stage_simulation=workspace_subtasks.simulation(t),owner=owner,status="PENDING")
                    for x in plan["proposal"]])
                plan.pop("kept",None)
                plan.pop("missing",None)
                break
        except (ValueError,RuntimeError,httpx.HTTPError) as exc:
            if isinstance(exc,external_models.ProviderFailure):delegation.suspend(state,exc)
            t["lab_inconclusive"]="Test plan: "+recovery.clean(exc)[:220]
            plan["detail"]=t["lab_inconclusive"]
            return []
    if plan.get("revision")!=revision:
        for case in plan["cases"]:
            if case.get("module_test"):
                case.pop("module_test")
                for row in case.get("module_queue",{}).get("tests",[]):
                    if row["status"]=="VERIFIED_PASS":row["status"]="UNVERIFIED"
            case["status"]="PENDING"
            case.pop("lab_defect",None)
            case.pop("source_gap",None)
            case.pop("lab_tried",None)
            case.pop("legacy_evidence_review",None)
        plan["revision"]=revision
    plan.pop("detail",None)
    attempted=set()
    def run_case(case,recover=False):
        case.pop("lab_tried",None)
        case["owner"]=owner
        progress("QA · "+case["task"],"QA","QA")
        try:
            qa_lab.run_single(b,state,case,[],bundle,entry,reads,outputs,baseline,progress,False,focused=True,unavailable=unavailable,recovery_parent=t if recover else None,local_models=local)
        except qa_lab.SourceContractGap as exc:
            case.update(status="UNVERIFIED",detail=str(exc))
            progress("QA · source concern · "+case["task"],"QA","QA")
            return
        except qa_lab.ProductFailure as exc:
            case.update(status="VERIFIED_FAIL",detail=str(exc))
            progress("QA · VERIFIED_FAIL · "+case["task"],"QA","QA")
            return
        if case.get("module_test"):case.update(status="VERIFIED_PASS",detail=case["module_test"]["evidence"]["reason"])
        else:case.update(status="UNVERIFIED",detail=case.get("lab_inconclusive","Test not verified"))
        progress("QA · "+case["status"]+" · "+case["task"],"QA","QA")
        if case["status"]=="UNVERIFIED":review_stalled_test(b,state,case,bundle,baseline,owner,local,unavailable,progress)
    for case in plan["cases"]:
        recheck_legacy_proof(b,state,case,bundle,baseline,owner,local,unavailable,progress)
        review_stalled_test(b,state,case,bundle,baseline,owner,local,unavailable,progress)
    # Complete the regular pass before spending strategic recovery on a blocker.
    # A resumed exhausted case goes straight to the same recovery controller.
    for case in plan["cases"]:
        if case.get("module_test") or case["status"] in ("VERIFIED_PASS","VERIFIED_FAIL") or case.get("source_gap"):continue
        serial=case.get("module_queue",{"tests":[]})
        authorized=challenge_plan(b,state,plan,case,bundle,baseline,owner,local,unavailable,progress,attempted)
        if retained_correction(case,head,"module63:"+revision+":"+head):
            authorized=True
            state["log"].append("QA module · retained classification · one probe correction · "+case["task"])
        if queue.disputed(serial) and not queue.active(serial) and not authorized:
            # A candidate revision change resets case status to PENDING, but
            # disputed required proofs still need strategic recovery. Never
            # strand them outside both the regular and recovery passes.
            if case["status"]=="PENDING":
                case.update(status="UNVERIFIED",detail="Retained disputed proof needs recovery against the current candidate")
                state["log"].append("QA module · queued retained dispute for recovery · "+case["task"])
            continue
        run_case(case)
        if challenge_plan(b,state,plan,case,bundle,baseline,owner,local,unavailable,progress,attempted):
            run_case(case)
        recheck_legacy_proof(b,state,case,bundle,baseline,owner,local,unavailable,progress)
    import foreman_control as fc
    # Round-robin across still-blocked obligations. A foreman decision buys
    # one attempt, never bypasses proof, and the shared scope ledger is the cap.
    stopped=set()
    for _ in range(fc.MAX_DECISIONS):
        progressed=False
        for index,case in enumerate(plan["cases"]):
            if index in stopped or case.get("module_test") or case["status"]!="UNVERIFIED" or case.get("source_gap"):continue
            if not qa_lab.exhausted_diagnosis(case,"module63:"+revision+":"+head):continue
            if not getattr(b,"manager",""):continue
            before=len(t.get("foreman_decisions",[]))
            run_case(case,recover=True)
            if challenge_plan(b,state,plan,case,bundle,baseline,owner,local,unavailable,progress,attempted):
                run_case(case)
            recheck_legacy_proof(b,state,case,bundle,baseline,owner,local,unavailable,progress)
            decisions=t.get("foreman_decisions",[])[before:]
            selected=[r for r in decisions if r["action"] not in ("pause","handover")]
            if not selected:
                stopped.add(index)
                continue
            progressed=True
            for row in selected:
                outcome={"VERIFIED_PASS":"verified","VERIFIED_FAIL":"product_failure"}.get(case["status"],
                         "source_concern" if case.get("source_gap") else "unverified")
                fc.settle(b,state,t,row,outcome,case.get("detail","Module obligation remains unverified"))
        if not progressed:break
    failed=[c for c in plan["cases"] if c["status"]=="VERIFIED_FAIL"]
    pending=[c for c in plan["cases"] if c["status"]!="VERIFIED_PASS" and c not in failed]
    passed=len(plan["cases"])-len(failed)-len(pending)
    summary=f"{passed} passed, {len(failed)} failed, {len(pending)} unverified"
    state["log"].append("QA module suite · "+summary)
    gaps=[c for c in pending if c.get("source_gap")]
    if gaps:
        raise qa_lab.SourceContractGap("Module suite: "+"; ".join(c["task"]+": "+c["detail"] for c in gaps)
                                       +"; "+summary+("; measured failures: "+"; ".join(c["task"]+": "+c["detail"] for c in failed) if failed else ""))
    if failed:
        raise qa_lab.ProductFailure("Module suite: "+summary+"; "+"; ".join(c["task"]+": "+c["detail"] for c in failed))
    if pending:
        t["lab_inconclusive"]=summary+"; "+"; ".join(c["task"]+": "+c["detail"] for c in pending)
        return []
    specs=[c["module_test"] for c in plan["cases"]]
    t["module_tests"]=specs
    # Keep the existing accepted-ticket sentinel, with a summary for old clients.
    proof=dict(task=t["task"],status="PASS",test=summary,baseline_failures=sum(x["evidence"]["baseline_failures"] for x in specs),
               comparisons=sum(x["evidence"]["comparisons"] for x in specs),reason="All independently reviewed obligations passed")
    t["module_test"]=dict(specs[0],evidence=proof)
    t.pop("lab_inconclusive",None)
    t.pop("qa_gap",None)
    t["qa_plan_attempted"]=True
    return [x["evidence"] for x in specs]
