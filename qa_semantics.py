"""Small deterministic checks for generated browser QA, not product assertions.

Only explicit stability contracts get duration and sampled-action requirements.
Literal user/operator expectations and saved regression scenarios are not rewritten.
"""
import re
import loss_evidence

STABILITY={"unchanged_text","unchanged_canvas"}
ACTION_WORDS=STABILITY|{"changed_text","changed_canvas"}
INTERACTIONS={"click","key","fill","select","hover"}


def contract(t):
    return " ".join((t.get("task",""),t.get("user_contract") or t.get("check","")))


def aliases(case,t):
    """An action word in a value is a protocol error unless the contract names it."""
    goal=contract(t).lower()
    return {i:s["value"].strip().lower() for i,s in enumerate(case.get("steps",[]),1)
            if s.get("action") in ("text","exact_text") and isinstance(s.get("value"),str)
            and s["value"].strip().lower() in ACTION_WORDS and s["value"].strip().lower() not in goal}


def case_problem(case,t):
    if loss_evidence.supported(t):
        measured=False
        for step in case["steps"]:
            if step["action"]=="click" and step.get("selector")=="#restart":
                return "Restart belongs to the separate reset ticket. Verify only the loss transition here."
            if step["action"]=="advance" and step.get("until_loss"):measured=True
            if (step.get("selector") in ("#overlay","#overlay-text") and
                    step["action"] in ("visible","text","exact_text") and not measured):
                return "Observe positive Lives through zero with advance until_loss=true before asserting Game Over."
    if bad:=aliases(case,t):
        i,action=next(iter(bad.items()))
        return f"Step {i}: {action} is a browser action, not literal expected text. Set action={action}; omit value and assertion timeout."
    if extra:=relative_literals(case,t):
        i=next(iter(extra))
        return f"Step {i}: invented absolute numeric status snapshot for a relative idle contract. Use sampled stability, not a hard-coded initial counter."
    return ""


def requirements(t):
    goal=contract(t)
    # Do not infer arbitrary timing from numbers in the brief, or from timeouts.
    # Limit the deterministic guard to an explicit wait plus an idle/stability goal.
    wait=re.search(r"\bwait\s+(?:for\s+)?(\d{1,5}(?:[.,]\d{1,3})?)\s*(milliseconds?|ms|seconds?|secs?|s)\b",goal,re.I)
    if not wait or not re.search(r"\b(?:idle|unchanged|stable|constant|no\s+\w+\s+move|does not change)\b",goal,re.I):
        return None
    ms=round(float(wait[1].replace(",","."))*(1 if wait[2].lower().startswith(("ms","millisecond")) else 1000))
    if not 0<ms<=45000:return None
    kinds=set()
    if re.search(r"\b(?:text|status|hud|counter|countdown|values?)\b",goal,re.I):kinds.add("unchanged_text")
    if re.search(r"\bcanvas\b",goal,re.I) and re.search(r"\b(?:idle|static|no\s+\w+\s+move|unchanged canvas|canvas remains)\b",goal,re.I):
        kinds.add("unchanged_canvas")
    if not kinds:return None
    pre_click=bool(re.search(r"\b(?:without|before)\s+clicking\b",goal,re.I))
    idle_click=bool(re.search(r"\bclicking\s+(?:the\s+)?canvas\b[^.\n]{0,180}\b(?:no|does not|must not|unchanged)\b",goal,re.I)) and "unchanged_canvas" in kinds
    return ms,kinds,pre_click,idle_click


def browser_required(state,t,cases=()):
    """Do not replace an explicitly observed browser contract with a module probe."""
    return bool(state.get("qa_candidate_planning") and not t.get("operator_qa") and
                (requirements(t) or placement_target(t) or any(case_problem(c,t) for c in cases)))


def placement_target(t):
    match=re.search(r"\btower placement from (#[a-zA-Z_][\w-]*)\b",contract(t),re.I)
    return match[1] if match else None


def placement_problem(cases,t):
    """For an explicit toolbar-placement goal on a known canvas, require actual placement."""
    toolbar=placement_target(t)
    if not toolbar:return ""
    blueprint=t.get("qa_candidate_controls") or {}
    canvases={x["selector"] for x in blueprint.get("controls",[]) if x.get("tag")=="canvas" and x.get("selector")}
    if not canvases:return ""
    ident=re.escape(toolbar[1:])
    scope=rf"""^(?:[a-zA-Z][\w-]*)?(?:{re.escape(toolbar)}|\[id\s*=\s*(?:"{ident}"|'{ident}'|{ident})\s*\])(?:\s*>\s*|\s+)[^\s>]+"""
    for case in cases:
        selected=False
        placed=False
        for step in case["steps"]:
            action=step["action"]
            selector=step.get("selector","")
            if action=="click":
                if "," not in selector and re.match(scope,selector):
                    selected=True
                elif selected and selector in canvases and step.get("x",-1)>=0 and step.get("y",-1)>=0:
                    placed=True
            elif placed and action in ("text","exact_text","changed_text","changed_canvas"):
                return ""
    return ("Tower placement proof incomplete: select a real toolbar control, click a valid build point on the observed canvas "
            "with x/y derived from candidate source or observation, then assert the placement effect (such as the actual gold cost). "
            "Selecting a tower is not placing it.")


def instructions(t):
    req=requirements(t)
    placement=(" For explicit tower placement, inspect the candidate placement handler, canvas/map geometry and cost; "
               "select the real toolbar button (scope with the actual container, adding the exact observed label if needed), then click a valid board point "
               "using x/y and assert the resulting placement effect. Do not invent coordinates or deduct gold on selection alone."
               if placement_target(t) else "")
    if loss_evidence.contract(t):
        placement+=" For a #status HUD showing Lives and #overlay, assert hidden on load and during play. Use action=advance value=180000 until_loss=true without selector to observe positive Lives through zero. Then assert visible #overlay and exact Game Over text. Exclude restart."
    if not req:return placement
    ms,kinds,pre_click,idle_click=req
    actions=", ".join(sorted(kinds))
    msg=f" Explicit timed stability contract: wait value MUST be at least {ms} milliseconds, then use {actions} as actions, never as literal values. These actions are implemented by Chromium and compare actual samples, including transient changes. Do not invent absolute initial counter values when the contract only requires stability."
    if pre_click:msg+=" Observe the full wait before any click or other interaction."
    if idle_click:msg+=" After the wait assertions, click the canvas (actual selector), then repeat both stability assertions on the same selectors. Do not start the game to perform an idle check."
    return msg+placement


def suite_problem(cases,t):
    for case in cases:
        if reason:=case_problem(case,t):return reason
    return stability_problem(cases,t) or placement_problem(cases,t)


def stability_problem(cases,t):
    req=requirements(t)
    if not req:return ""
    ms,kinds,pre_click,idle_click=req
    waited=set()
    after_click=set()
    for c in cases:
        steps=c["steps"]
        for i,s in enumerate(steps):
            action=s["action"]
            if action not in kinds or not s.get("selector"):continue
            prefix=steps[max(0,s.get("before_step",0)-1):i]
            if (not pre_click or not any(a["action"] in INTERACTIONS for a in steps[:i])) and sum(
                    int(a["value"]) for a in prefix if a["action"]=="wait")>=ms:
                waited.add((action,s["selector"]))
            for q in prefix:
                if q["action"]=="click" and q.get("selector"):
                    after_click.add((action,s["selector"],q["selector"]))
    if not kinds<={a for a,_ in waited}:
        return f"Timed stability proof incomplete: require a real wait of at least {ms} ms followed by {', '.join(sorted(kinds))}. Assertion timeouts do not count."
    if idle_click:
        canvas={sel for action,sel in waited if action=="unchanged_canvas"}
        if not any(all(any(a==kind and (a,sel) in waited and click==target
                           for a,sel,click in after_click) for kind in kinds) for target in canvas):
            return "Idle interaction proof incomplete: click the tested canvas and repeat the same text and canvas stability assertions."
    return ""


def relative_idle_status(t):
    """Recognize only a closed, explicit relative game idle contract.

    Other goals (including any requested numerical value) stay with ordinary
    independent QA. Never infer absolute initial values from game defaults.
    """
    goal=t.get("user_contract") or t.get("check","")
    pattern=(r"Load the page and wait (?:for )?\d+(?:[.,]\d+)? (?:milliseconds?|ms|seconds?|secs?|s) "
             r"without clicking #[\w-]+: no enemies move on the (?:\d+\s*[x×]\s*\d+ )?canvas, "
             r"the (#[\w-]+) wave/enemies/countdown values stay constant, and clicking the canvas "
             r"places no tower and does not change gold\.?")
    match=re.fullmatch(pattern,goal.strip(),re.I)
    return match[1] if match else None


def relative_literals(case,t):
    """Detect extra composite numeric snapshots on the very same stable status.

    Only the explicitly relative contract above qualifies. Keep other literal
    assertions and all operator/accepted tests untouched.
    """
    selector=relative_idle_status(t)
    if not selector or stability_problem([case],t):return {}
    steps=case["steps"]
    result={}
    for i,step in enumerate(steps,1):
        if step["action"] not in ("text","exact_text") or step.get("selector")!=selector:continue
        value=step.get("value","")
        if len(re.findall(r"(?:^|\|)\s*[^|:]+:\s*\d+(?:[.,]\d+)?",value))<3:continue
        # The status proof must take place after the last actual interaction.
        last=max((j for j,x in enumerate(steps[:i-1]) if x["action"] in INTERACTIONS),default=-1)
        if not any(x["action"]=="unchanged_text" and x.get("selector")==selector for x in steps[last+1:i-1]):continue
        result[i]=value
    return result


def idle_trace_proves(case,t,row):
    """Independent mechanical audit of this specific relative contract only."""
    selector=relative_idle_status(t)
    if not selector or row.get("status")!="PASS" or row.get("name")!=case["name"] or suite_problem([case],t):return False
    steps=case["steps"]
    trace=row.get("trace",[])
    if len(steps)!=len(trace):return False
    if any(s["action"]!=r.get("action") or s.get("selector","")!=r.get("selector","") or
           r.get("step")!=i or r.get("status")!="OK" for i,(s,r) in enumerate(zip(steps,trace),1)):return False
    canvas={s.get("selector") for s in steps if s["action"]=="unchanged_canvas"}
    clicks=[s.get("selector") for s in steps if s["action"] in INTERACTIONS]
    if len(canvas)!=1 or clicks!=list(canvas) or any(s.get("selector")!=selector for s in steps if s["action"]=="unchanged_text"):return False
    for s,r in zip(steps,trace):
        if s["action"]=="wait" and r.get("ms",0)<int(s["value"]):return False
        if s["action"] in STABILITY:
            if r.get("matched")!=1 or r.get("changed") is not False or r.get("samples",0)<2:return False
            if s["action"]=="unchanged_text":
                # Observed status must actually expose all required values.
                text=r.get("sampled_text","")
                if not all(re.search(pattern,text,re.I) for pattern in (
                        r"\bwave\s*:?\s*\d",r"\benemies\s*:?\s*\d",
                        r"\b(?:next wave|countdown)\s*:?\s*\d",r"\bgold\s*:?\s*\d")):return False
    return True
