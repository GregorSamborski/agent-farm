"""Automatic workspace QA. Plan from the accepted tree, generate, heal on stage."""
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


def assertions(case):
    return [{k:v for k,v in s.items() if k!="timeout_ms"} for s in case["steps"]
            if s["action"] not in ("wait","click","hover","select","fill","key")]


def heal(b,state,cases,report,bundle,entry,progress,scoped=False):
    """Use a private working copy. A scoped repair must never replace the full plan."""
    rows=report.get("qa_results") or []
    if not cases or report.get("issues") or len(rows)!=len(cases):return report
    if not any(qa_guard.invalid(r) or (r.get("status")=="FAIL" and
               (r.get("trace") or [{}])[-1].get("observed")=="hidden") for r in rows):return report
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
    for i in changed:
        full[indexes[i]]=work[i]
        cases[i]=work[i]
    state["qa_cases"]=full
    events=state.setdefault("qa_revisions",[])
    events.extend(local.get("qa_revisions",[]))
    del events[:-30]
    state["log"].append(f"QA Healer · {len(changed)} revisions · {'ticket' if scoped else 'final'} · assertions preserved")
    return checked
