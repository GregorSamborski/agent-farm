"""One repair policy for candidate defects and disputed assertions.

The foreman chooses a strategy; the worker edits an isolated candidate and
runs the existing acceptance gates. Nothing here commits work or marks a test
as passed.
"""
import json
import re

import recovery as rec
import foreman_control as fc


def digest_of(state):
    return state.get("workspace_checkpoint",{}).get("candidate",{}).get("body",{}).get("diff")


def intent(b,state,t,actor,eligible,reason,kind,progress,repairs,diff,reads,outputs,
           report=None,stage=None,paths=(),disputed=(),final_actor=None):
    """Return a bounded, actionable decision or None with the checkpoint intact."""
    import ticket_qa as tq
    import delegation
    fp=digest_of(state)
    if not b.autonomy or not fp or repairs<=0:return None
    import model_rescue
    eligible=model_rescue.developers(b,state,eligible)
    choices={"edit_"+fc.fingerprint(m)[:12]:"Repair the current staged source with "+m for m in eligible}
    routes={fc.fingerprint(m)[:12]:m for m in eligible}
    choices.update({"rework_"+key:"Use a different implementation and rework the affected component with "+m+
                    ". Keep all unaffected files, accepted behavior and tests." for key,m in routes.items()})
    owned=tq.select(state,state.get("qa_cases",[]),t)
    disputed=list(disputed)
    if (kind=="dispute" and disputed and not t.get("operator_qa") and
            all(c in owned for c in disputed) and not any(x.get("transition")=="PASS_TO_FAIL" for x in t.get("qa_comparison",{}).get("checks",[]))):
        choices["replan"]="Correct only the disputed generated browser scenarios; keep all other checks and the entire goal"
    if kind=="inherited":
        choices["handoff_review"]="Keep pending changes for the operator if no concrete product defect is proven. Do not fit CSS to an unverified viewport or remove elements to satisfy a selector."
    reviewers={}
    if kind=="final_uncertain":
        alternatives=[getattr(b,k,"") for k in ("reviewer","qa_model","manager_backup")]
        for m in delegation.available(b,state,alternatives):
            if m and m not in (actor,final_actor):
                key="final_"+fc.fingerprint(m)[:12]
                reviewers[key]=m
                choices[key]="Independently review the named missing evidence with "+m
    if not choices:return None
    report=report or {}
    rows=report.get("qa_results") or state.get("qa_results") or t.get("ticket_qa",{}).get("results") or []
    comparison=(t.get("qa_comparison") or {}).get("checks",[])
    failed=[dict(name=r.get("name"),status=r.get("status"),kind=r.get("failure_kind"),
                 detail=rec.clip(rec.clean(r.get("detail","")),240)) for r in rows if r.get("status")!="PASS"]
    # Fingerprint actual observed failures (no timestamps, model prose or candidate hash).
    observations=sorted({(r.get("status",""),r.get("kind") or "",r.get("detail") or "") for r in failed})
    machine=dict(kind=kind,failed=observations,issues=report.get("issues",[])[:4])
    if kind=="final_uncertain":
        responsive=state.get("responsive_review") or {}
        machine["layouts"]=responsive.get("layouts",[])
        machine["visual_status"]=responsive.get("status")
    elif not failed or kind in ("edit_validation","source_contract"):
        machine["reason"]=rec.clean(reason)[:500]
    scope="repair:"+state.get("workspace_head","")+":"+str(t.get("qa_round",0))
    packet=dict(machine_failure=machine,brief=rec.clip(rec.clean(b.prompt),1200),
                failure=rec.clean(reason)[:500],
                tests=[dict(name=r.get("name"),transition=r.get("transition")) for r in comparison][:12],
                retained=[r.get("name") for r in rows if r.get("status")=="PASS"][:12],
                disputed=[dict(name=c["name"],steps=c.get("steps",[])) for c in disputed][:3],
                current_diff=rec.clip(rec.clean(diff),1800),
                final=rec.scrub(state.get("workspace_final")),
                instruction=("Use source repair only when actual code or evidence suggests a concrete improvement. "
                             "An uncertain final review can also be independently checked; do not shop for a pass." if kind=="final_uncertain" else
                             "Two or more independent final panel reviewers voted repair. Consider each majority member's proposed correction and verification, not optional minority suggestions. Preserve accepted stages and all mandatory tests. A panel opinion is not a measured failure." if kind=="final_panel_repair" else
                             "Independently corroborated source concern, not a measured test failure. Inspect cited staged code and exact requirement; preserve all test obligations." if kind=="source_contract" else
                             "Preserve passing behavior; make the smallest useful change or repair the genuinely disputed test."),
                responsive=rec.clip(rec.clean(json.dumps(state.get("responsive_review"))),500))
    # Read actual staged source, even if the previous writer never requested it.
    if stage is not None:
        candidates=sorted(dict.fromkeys(paths),key=lambda p:
            (not (p in t["task"] or p in t["check"]),p not in outputs,len(p),p))
        snippets=[]
        for path in candidates[:4]:
            try:
                from pathlib import Path
                node=(stage/path).resolve()
                if not node.is_file() or not node.is_relative_to(Path(stage).resolve()):continue
                with node.open(encoding="utf-8") as f:text=f.read(1600)
                snippets.append(dict(path=path,text=rec.clip(rec.clean(text),1000)))
            except (OSError,UnicodeError):continue
        packet["current_source"]=snippets
    # Fit the whole packet even when the previous incident contained large traces.
    limit=min(12000,max(4000,(getattr(b,"context_tokens",16384)-4096)*2))
    for key in ("current_source","disputed","current_diff","tests","retained","responsive","brief"):
        if len(json.dumps(packet))<=limit:break
        packet[key]=rec.clip(json.dumps(packet.get(key,""),ensure_ascii=False),350)
    if len(json.dumps(packet))>limit:
        packet["machine_failure"]=dict(kind=kind,failed=failed[:3],reason=rec.clean(reason)[:300])
    row=fc.choose(b,state,t,scope,packet,choices,progress,repairs,actor,elastic=True)
    if not row:
        # A failed advisory call must not prevent an otherwise available repair.
        # The same action cannot be retried on identical observations.
        incident=fc.incident_key(packet)
        used={r["action"] for r in t.get("foreman_decisions",[]) if r.get("scope")==scope and r.get("incident")==incident}
        action=next((k for k in choices if k not in used and k.startswith(("edit_","rework_"))),None)
        if not action or kind in ("final_uncertain","inherited"):return None
        row=dict(scope=scope,incident=incident,action=action,manager="worker",
                 reason="Inspect the pending source and address the reproduced failure using the supplied evidence.")
        t.setdefault("foreman_decisions",[]).append(row)
        state["log"].append("Recovery · advisory decision unavailable · trying configured developer")
    action=row["action"]
    if action in ("pause","handoff_review"):return None
    if action in reviewers:
        t["final_recheck"]=dict(candidate=fp,model=reviewers[action],
            previous=rec.scrub(state.get("workspace_final")),reason=row["reason"])
        state["log"].append("Recovery · independent final evidence review · "+reviewers[action])
        return {"action":"review"}
    if action=="replan":
        t["qa_strategy"]=dict(action="replan",candidate=fp,case=disputed[0]["name"],reason=row["reason"])
        for case in disputed:t.setdefault("invalid_browser",{})[case["name"]]=rec.clean(reason)[:400]
        t.pop("qa_plan_attempted",None)
        state["log"].append("Recovery · revising disputed tests only")
        return {"action":"qa"}
    model=routes.get(action.split("_",1)[-1])
    if not model:return None
    relevant={r["name"] for r in failed}
    cases=[c for c in state.get("qa_cases",[]) if c["name"] in relevant]
    traces=[dict(name=r.get("name"),trace=rec.scrub([{k:s[k] for k in ("action","selector","status","matched","observed","expected") if k in s}
             for s in r.get("trace",[])[-5:]])) for r in rows if r.get("status")!="PASS"]
    evidence=dict(failure=rec.clean(reason)[:500],failed=failed[:8],
                  cases=rec.clip(json.dumps(rec.scrub(cases),ensure_ascii=False),2200),
                  traces=rec.clip(json.dumps(traces,ensure_ascii=False),1600),
                  passed=packet.get("retained"),comparison=packet.get("tests"),
                  final=packet.get("final"),responsive=packet.get("responsive"))
    plan=dict(action="edit",candidate=fp,head=state.get("workspace_head"),
              model=model,reason=row["reason"],evidence=evidence,incident=row["incident"],
              approach="rework" if action.startswith("rework_") else "focused")
    t["repair_pending"]=plan
    for key in ("qa_strategy","qa_recovery","restart_strategy","recovery","loop_next","handoff"):
        t.pop(key,None)
    state["log"].append("Recovery · retain candidate · "+model+" · "+row["reason"][:250])
    return plan


def pending(state,t):
    plan=t.get("repair_pending")
    if (isinstance(plan,dict) and plan.get("action")=="edit" and
            plan.get("candidate")==digest_of(state) and plan.get("head")==state.get("workspace_head")):
        return plan
    t.pop("repair_pending",None)
    return None


def required_reads(paths,task,check,selected):
    """Include explicit source references before optional model-requested windows."""
    result=[]
    for path in paths:
        pattern=r"(?<![\w./-])"+re.escape(path)+r"(?![\w/-]|[.]\w)"
        if re.search(pattern,task+" "+check) and re.search(r"\.[a-zA-Z0-9]{1,8}$",path):
            result.append(path)
    return list(dict.fromkeys(result+list(selected)))[:8]
