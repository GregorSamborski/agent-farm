"""Automatic workspace QA: accepted regressions, staged planning and healing."""
from copy import deepcopy
from html.parser import HTMLParser
import base64
import re
import automatic_qa as qa
import qa_guard
import recovery
from qa_baseline import fingerprint
from ticket_qa import Blocked

PROBE = {"name":"Inspect starting page","steps":[{"action":"visible","selector":"body"}]}


class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items=[]
        self.hidden=[]

    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        hidden="hidden" in attrs or bool(self.hidden and self.hidden[-1][1])
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.hidden.append((tag,hidden))
        if len(self.items)>=40:return
        if tag not in ("button","a","select","input","textarea","canvas") and not attrs.get("id"):return
        ident=attrs.get("id") or ""
        selector="#"+ident if re.fullmatch(r"[a-zA-Z_][\w-]{0,78}",ident,re.ASCII) else tag
        self.items.append(dict(tag=tag[:48],selector=selector[:80],hidden=hidden,
                               disabled="disabled" in attrs,role=(attrs.get("role") or "")[:40]))

    def handle_endtag(self,tag):
        for i in reversed(range(len(self.hidden))):
            if self.hidden[i][0]==tag:
                del self.hidden[i:]
                return


def plan(state,head,initial,bundle,progress):
    entry=initial.get("entry")
    goals=initial["acceptance"]
    key=fingerprint([head,entry,goals])
    cached=state.get("qa_blueprint") or {}
    if cached.get("key")==key and cached.get("source")=="browser":
        state["log"].append("QA Planner · reused observations for "+head[:10])
        return cached
    progress("QA Planner · inspecting initial controls","Chromium","QA")
    parsed=Controls()
    observed=[]
    source="no entry"
    if entry and entry in bundle:
        source="HTML only"
        parsed.feed(base64.b64decode(bundle[entry]["data"]).decode(errors="replace")[:200000])
        try:
            # A probe never contributes to acceptance, QA results or the saved suite.
            report=qa.run_browser(bundle,False,entry,[PROBE],progress)
            rows=report.get("qa_results") or []
            if not report.get("issues") and rows and rows[0].get("status")=="PASS":
                source="browser"
                for node in (report.get("observed") or [])[:32]:
                    tag=str(node.get("tag","")).lower()[:32]
                    # Do not collect form values or arbitrary page text.
                    label=str(node.get("text",""))[:100] if tag in ("button","a") else ""
                    observed.append(dict(tag=tag,id=str(node.get("id",""))[:80],label=label))
        except (RuntimeError,ValueError):
            state["log"].append("QA Planner · browser probe unavailable")
    objectives=[]
    # Link only explicit matches, never invent a selector from task prose.
    buttons=[x for x in observed if x["tag"]=="button" and x["label"].strip()]
    for goal in goals:
        check=goal["check"]
        route="visual" if re.search(r"\b(colou?rs?|shapes?|appearance|visual|larger|bigger|wygląd|kolor)\b",check,re.I) else "browser"
        if re.search(r"\b(audio|sound|audible|dźwięk)\b",check,re.I):route="manual"
        terms=set(re.findall(r"\w{3,}",(goal["task"]+" "+check).lower()))
        labels=[x["label"] for x in buttons if set(re.findall(r"\w{3,}",x["label"].lower())) & terms]
        evidence={"visual":"Compare the target before and after the action using visual QA.",
                  "manual":"Record unsupported evidence as manual. Do not infer it from pixels.",
                  "browser":"Verify prerequisites, perform the action, assert a specific observable result."}
        objectives.append(dict(ticket=goal["ticket"],expected=check[:500],route=route,
                               candidate_labels=labels[:5],evidence=evidence[route]))
    result=dict(key=key,head=head,source=source,objectives=objectives,
                controls=recovery.scrub(parsed.items),visible=recovery.scrub(observed))
    state["qa_blueprint"]=result
    state["log"].append(f"QA Planner · {source} · {len(observed)} visible controls · {len(goals)} goals")
    return result


def generate(b,state,progress,root,initial,bundle,head):
    context=dict(initial,blueprint=plan(state,head,initial,bundle,progress))
    cases=qa.create(b,state,progress,root,context)
    state["log"].append(f"QA Generator · {len(cases)-state.get('qa_previous',0)} new cases · {len(state.get('qa_skipped',[]))} unverified")
    return cases


def defer(state,root,tickets):
    """Keep accepted regressions; new executable scenarios need a candidate."""
    suite=qa.merge_cases(qa.previous(root),[])
    state.update(qa_candidate_planning=True,qa_cases=suite,qa_previous=len(suite),
                 qa_skipped=[],qa_bindings={},qa_coverage=[
                     dict(ticket=n,status="missing",cases=[]) for n in range(1,len(tickets)+1)])
    state.pop("qa_rejected",None)
    for t in tickets:
        if t.get("kind") not in ("REVIEW","DIAGNOSE"):t["qa_gap"]="missing"
    state["log"].append(f"QA · {len(suite)} saved regression cases; new scenarios deferred until staged implementation")
    return suite


def source_handoff(bundle,entry,outputs,placement=False):
    """Worker-derived handoff, not a developer's unverified success claim."""
    paths=list(dict.fromkeys([*outputs,*bundle]))
    excerpts=[]
    remaining=7000
    for path in paths:
        if path==entry or path not in bundle or not path.endswith((".html",".js",".mjs",".css")):continue
        if remaining<=0 or len(excerpts)>=5:break
        code=base64.b64decode(bundle[path]["data"]).decode(errors="replace")
        limit=min(remaining,2600)
        if len(code)>limit:
            # Keep handler and selector lines as well as a bounded source prefix.
            lines=[line.strip()[:240] for line in code.splitlines()
                   if re.search(r"getElementById|querySelector|addEventListener|innerText|textContent|classList|hidden|disabled",line)]
            head=code[:limit//2]
            code=head+"\n[Selected source lines; other content omitted]\n"+"\n".join(lines)
            if placement:
                # The actual coordinate conversion and build rules are more useful
                # than a generic file prefix for point-specific interaction QA.
                full=base64.b64decode(bundle[path]["data"]).decode(errors="replace")
                hits=list(re.finditer(r"getBoundingClientRect|offset[XY]|client[XY]|placeTower|canPlace|isBuildable",full,re.I))
                if hits:
                    windows=[]
                    for hit in hits[:12]:
                        start=max(0,hit.start()-250)
                        end=min(len(full),hit.end()+500)
                        if windows and start<=windows[-1][1]:
                            windows[-1]=(windows[-1][0],max(windows[-1][1],end))
                        else:windows.append((start,end))
                    code="\n[Selected point-interaction source]\n".join(full[a:z] for a,z in windows)+"\n[Other source]\n"+code
        text=code[:limit]
        excerpts.append(dict(path=path,text=text))
        remaining-=len(text)
    return recovery.scrub(dict(changed_files=list(outputs)[:24],source_excerpts=excerpts))


def selector_type_problem(selector,blueprint,contract=""):
    """Detect a contradictory leading type/ID compound, not arbitrary CSS."""
    if "," in selector or selector in contract:return ""
    match=re.match(r"""^([a-zA-Z][\w-]*)(?:#([a-zA-Z_][\w-]*)|\[id\s*=\s*(?:"([\w-]+)"|'([\w-]+)'|([\w-]+))\s*\])(?=$|[\s>+~.:#\[])""",selector,re.ASCII)
    if not match:return ""
    tag=match[1].lower()
    ident=next(x for x in match.groups()[1:] if x is not None)
    tags={x.get("tag","").lower() for x in blueprint.get("visible",[]) if x.get("id")==ident}
    tags.update(x.get("tag","").lower() for x in blueprint.get("controls",[]) if x.get("selector")=="#"+ident)
    tags.discard("")
    if len(tags)!=1 or tag in tags:return ""
    return (f"Selector {selector} claims #{ident} is <{tag}>; candidate evidence shows <{next(iter(tags))}>. "
            f"Use the observed container #{ident} and a real descendant control or exact observed label.")


def grounding_problem(case,t,bundle,entry,blueprint):
    """Reject unsupported bare ID guesses in *new drafts*, never old results.

    A required selector explicitly named in the independent contract can be
    missing in the product and must be allowed to fail. Dynamic IDs present
    in source are allowed too. Unknown IDs are a planning gap, not a PASS.
    """
    directive=t.get("directive") or {}
    contract=" ".join([t["task"],t.get("user_contract",t["check"]),
                       str(directive.get("required_changes",[])),str(directive.get("acceptance_criteria",[]))])
    source=None
    observed={"#"+x["id"] for x in blueprint.get("visible",[]) if x.get("id")}
    observed.update(x["selector"] for x in blueprint.get("controls",[]) if x.get("selector"))
    for step in case["steps"]:
        action=step["action"]
        if action in ("visible","hidden") and step.get("value"):
            return "Visibility assertions use the action alone; use hidden for hidden elements."
        selector=step.get("selector","")
        if reason:=selector_type_problem(selector,blueprint,contract):return reason
        if not re.fullmatch(r"#[a-zA-Z_][\w-]*",selector,re.ASCII) or selector in observed:continue
        ident=selector[1:]
        pattern=r"(?<![\w-])"+re.escape(ident)+r"(?![\w-])"
        if (re.search(r"(?<![\w-])#"+re.escape(ident)+r"(?![\w-])",contract)
                or re.search(r"\bid\s*(?:[=:]\s*|\s+)[\"']?"+re.escape(ident)+r"(?![\w-])",contract,re.I)):
            continue
        if source is None:
            source="\n".join(base64.b64decode(obj["data"]).decode(errors="replace")
                             for path,obj in bundle.items() if path.endswith((".html",".js",".mjs")))
        if re.search(pattern,source):continue
        return f"Unobserved selector {selector}: use an actual candidate control or an explicitly required selector. Do not invent IDs."
    return ""


def staged_controls(state,t,bundle,entry,progress):
    digest=state.get("workspace_checkpoint",{}).get("candidate",{}).get("body",{}).get("diff")
    if not digest:digest=fingerprint([entry,bundle])
    local=dict(log=state["log"],qa_blueprint=t.get("qa_candidate_controls",{}))
    initial=dict(entry=entry,acceptance=[dict(ticket=1,task=t["task"],check=t.get("user_contract",t["check"]))])
    result=plan(local,digest,initial,bundle,progress)
    t["qa_candidate_controls"]=result
    return result


def stage_plan(b,state,t,number,suite,bundle,entry,outputs,progress):
    """Compile new checks only after the actual staged implementation exists.

    Plan a single ticket, then bind its independent checks to that ticket.
    Never mutate saved or earlier accepted checks, and never regenerate a plan
    merely because a developer edits a candidate to satisfy it.
    """
    if not state.get("qa_candidate_planning") or t.get("qa_candidate_plan"):
        return
    if t.get("kind") in ("REVIEW","DIAGNOSE") or t.get("module_test"):
        return
    import qa_scope
    import qa_semantics
    import ticket_qa as tq
    import workspace_subtasks,qa_lab,module_test_queue
    if module_test_queue.outstanding(t,state.get("workspace_head","")):
        return  # Keep the outstanding module case; do not generate a substitute.
    if workspace_subtasks.simulation(t) and qa_lab.module_goal(state,t,tq.select(state,suite,t)):
        return  # Do not generate browser proxies for explicit internal simulation.
    digest=state.get("workspace_checkpoint",{}).get("candidate",{}).get("body",{}).get("diff")
    if not digest:digest=fingerprint([entry,bundle])
    local=dict(log=state["log"])
    goal=dict(ticket=number,task=t["task"],check=t.get("user_contract",t["check"]))
    initial=dict(entry=entry,acceptance=[goal],implementation_directive=t.get("directive"),
                 html=base64.b64decode(bundle[entry]["data"]).decode(errors="replace")[:6000],
                 implementation_handoff=source_handoff(bundle,entry,outputs,
                     placement=bool(qa_semantics.placement_target(t))),
                 candidate_grounded=True)
    initial["blueprint"]=plan(local,digest,initial,bundle,progress)
    state["log"].append(f"QA · compiling ticket {number} from staged source and controls")
    # Keep the actual suite as read-only context. The temporary generator state
    # must not reset the authoritative regression count or existing bindings.
    drafts=qa.create(b,local,progress,context=initial,prior_cases=suite)
    new=drafts[local["qa_previous"]:]
    for c in new:
        c["name"]=f"[T{number}] "+tq.TAG.sub("",c["name"])[:125]
    # Reuse the existing independent scope checks, restricted to this ticket.
    temp=dict(log=state["log"],qa_previous=0,qa_bindings={},
              qa_grounding=initial["blueprint"],qa_handoff=initial["implementation_handoff"])
    qa_scope.preflight(b,temp,[t],new,progress)
    names={c["name"] for c in suite}
    kept=[]
    for c in new:
        base=c["name"];i=2
        while c["name"] in names:
            c["name"]=base[:120]+f" ({i})";i+=1
        names.add(c["name"])
        suite.append(c)
        state["qa_bindings"][c["name"]]=t["task"]
        kept.append(c["name"])
    coverage=temp["qa_coverage"][0]
    coverage["ticket"]=number
    for row,name in zip(coverage["cases"],kept):row["name"]=name
    state["qa_coverage"]=[r for r in state["qa_coverage"] if r["ticket"]!=number]+[coverage]
    state["qa_coverage"].sort(key=lambda row:row["ticket"])
    state.setdefault("qa_unrelated",[]).extend(temp.get("qa_unrelated",[]))
    for skipped in local.get("qa_skipped",[]):
        item=dict(skipped,name=f"[T{number}] "+tq.TAG.sub("",skipped["name"])[:125])
        # Do not let the global skipped-case repair attach drafts to a different
        # ticket; targeted replan can recover the current ticket instead.
        item.pop("repair_id",None)
        state["qa_skipped"].append(item)
    state["qa_cases"]=suite
    t["qa_candidate_plan"]=digest
    t["qa_changed_files"]=list(outputs)[:24]
    t["qa_candidate_controls"]=initial["blueprint"]
    state["qa_blueprint"]=initial["blueprint"]
    semantic=qa_semantics.suite_problem(tq.select(state,suite,t),t) if not t.get("operator_qa") else ""
    invalid=0
    for c in new:
        if reason:=(qa_semantics.case_problem(c,t) if not t.get("operator_qa") else "") or grounding_problem(c,t,bundle,entry,initial["blueprint"]):
            invalid+=1
            t.setdefault("invalid_browser",{})[c["name"]]=reason
            state["log"].append("QA · rejected ungrounded draft · "+c["name"]+" · "+reason)
    if invalid or semantic:
        coverage["status"]=t["qa_gap"]="partial" if tq.select(state,suite,t) else "missing"
        if semantic:
            t["qa_missing_proof"]=[semantic]
            state["log"].append("QA · generated draft needs semantic correction · "+semantic)
    state["log"].append(f"QA · ticket {number}: {len(kept)-invalid} grounded scenarios; {coverage['status']} coverage")


def assertions(case):
    return [{k:v for k,v in s.items() if k!="timeout_ms"} for s in case["steps"]
            if s["action"] not in ("wait","click","hover","select","fill","key")]


def heal(b,state,cases,report,bundle,entry,progress,scoped=False,ticket=None):
    """Use a private working copy. A scoped repair must never replace the full plan."""
    rows=report.get("qa_results") or []
    if not cases or report.get("issues") or len(rows)!=len(cases):return report
    if not any(qa_guard.invalid(r) or (r.get("status")=="FAIL" and
               (r.get("trace") or [{}])[-1].get("observed")=="hidden") for r in rows):return report
    blueprint=(ticket or {}).get("qa_candidate_controls",{})
    if ticket and not ticket.get("operator_qa") and state.get("qa_candidate_planning"):
        import qa_semantics
        if any(selector_type_problem(s.get("selector",""),blueprint,qa_semantics.contract(ticket))
               for c in cases for s in c["steps"]):return report
    full=state.get("qa_cases",cases)
    prior=state.get("qa_previous",0)
    indexes=[]
    for c in cases:
        choices=[i for i,x in enumerate(full) if x is c]
        if len(choices)!=1:raise Blocked("QA Healer · ambiguous scenario identity")
        indexes.append(choices[0])
    if scoped and any(i<prior for i in indexes):raise Blocked("QA Healer · saved case in ticket scope")
    work=deepcopy(cases)
    local=dict(log=state["log"],qa_previous=0 if scoped else prior,qa_cases=work)
    checked=qa_guard.recheck_timing(b,local,work,report,bundle,entry,progress)
    if not checked.get("issues") and any(qa_guard.invalid(r) for r in checked.get("qa_results") or []):
        checked=qa_guard.repair(b,local,work,checked,bundle,entry,progress)
    if work==cases:return report
    if checked.get("issues") or len(checked.get("qa_results") or [])!=len(work):
        raise Blocked("QA Healer · incomplete rerun; original suite retained")
    if len(work)!=len(cases):raise Blocked("QA Healer · case count changed")
    changed=[]
    for i,(old,new) in enumerate(zip(cases,work)):
        if old==new:continue
        if (indexes[i]<prior or old["name"]!=new["name"] or assertions(old)!=assertions(new)
                or rows[i].get("status")=="PASS"):
            raise Blocked("QA Healer · protected test or assertion changed")
        try:qa.Case.model_validate(new)
        except ValueError as exc:raise Blocked("QA Healer · invalid revision") from exc
        changed.append(i)
    if ticket and not ticket.get("operator_qa") and state.get("qa_candidate_planning"):
        import qa_semantics
        if any(selector_type_problem(s.get("selector",""),blueprint,qa_semantics.contract(ticket))
               for i in changed for s in work[i]["steps"]):
            state["log"].append("QA Healer · discarded contradictory selector revision")
            return report
    for i in changed:
        full[indexes[i]]=work[i]
        cases[i]=work[i]
    state["qa_cases"]=full
    events=state.setdefault("qa_revisions",[])
    events.extend(local.get("qa_revisions",[]))
    del events[:-30]
    state["log"].append(f"QA Healer · {len(changed)} revisions · {'ticket' if scoped else 'final'} · assertions preserved")
    return checked
