"""Upgrade only the known unaccepted loss draft with an unmeasured prerequisite."""
from copy import deepcopy
import re


def contract(t):
    goal=t.get("user_contract") or t.get("check","")
    return bool(re.search(r"lives reach 0\b",goal,re.I) and "game over" in goal.lower()
                and "restart" not in goal.lower() and not t.get("operator_qa"))


def supported(t):
    controls=(t.get("qa_candidate_controls") or {}).get("controls",[])
    return contract(t) and {"#status","#overlay","#overlay-text","#start-game-button"}<={
        c.get("selector") for c in controls}


def steps():
    return [dict(action="hidden",selector="#overlay"),
            dict(action="click",selector="#start-game-button"),
            dict(action="wait",value="2000"),
            dict(action="hidden",selector="#overlay"),
            dict(action="hidden",selector="#overlay-text"),
            dict(action="advance",value="180000",until_loss=True),
            dict(action="visible",selector="#overlay",timeout_ms=1000),
            dict(action="exact_text",selector="#overlay-text",value="Game Over")]


def migrate(state,tickets,suite):
    import farm_team,automatic_qa as auto
    previous=state.get("qa_previous",0)
    if not isinstance(suite,list) or type(previous)!=int or not 0<=previous<=len(suite):return False
    if len(tickets)<2:return False
    active=next((i for i,t in enumerate(tickets) if t.get("status")!="done"),-1)
    if not 0<active<len(tickets)-1:return False
    t=tickets[active]
    if (t.get("status")!="active" or not supported(t) or t.get("directive") or t.get("user_contract")
        or t.get("check")!="Play until lives reach 0: the overlay appears with 'Game Over' only at that moment, and it is not shown on page load or during normal play before the loss."
        or not t.get("qa_candidate_plan") or t["qa_candidate_plan"]!=t["qa_candidate_controls"].get("head")
        or tickets[active-1].get("commit")!=state.get("workspace_head")
        or not any(x.get("status")=="pending" and "#restart" in x.get("check","") for x in tickets[active+1:])):return False
    owned=[(i,c) for i,c in enumerate(suite) if farm_team.draft_owner(state,tickets,suite,i,previous) is t]
    if len(owned)!=2:return False
    (i,first),(j,extra)=owned
    old=steps()[1:5]+[dict(action="wait",value="10000"),dict(action="visible",selector="#overlay",timeout_ms=15000),steps()[-1]]
    restart=[old[0],dict(action="wait",value="1000"),dict(action="click",selector="#game",x=320,y=240),
             dict(action="wait",value="5000"),old[5],dict(action="click",selector="#restart"),
             dict(action="wait",value="1000"),dict(action="visible",selector="#start-game-button"),old[2]]
    if first["steps"]!=old or extra["steps"]!=restart:return False
    names={first["name"],extra["name"]}
    def matches(row):
        case=first if row["name"]==first["name"] else extra
        trace=row.get("trace",[])
        n=6 if case is first else 5
        return (row.get("status")=="FAIL" and row.get("detail")=="visible #overlay expected visible, observed hidden"
                and len(trace)==n and trace[-1].get("observed")=="hidden"
                and all(r.get("action")==s["action"] and r.get("selector","")==s.get("selector","")
                    and r.get("step")==k and r.get("status")==("FAIL" if k==n else "OK")
                    for k,(r,s) in enumerate(zip(trace,case["steps"]),1)))
    rows=(t.get("ticket_qa") or {}).get("results",[])
    if len(rows)!=2 or {r.get("name") for r in rows}!=names or not all(map(matches,rows)):return False
    for context in (state,*tickets):
        for r in (context.get("qa_results") or [])+((context.get("ticket_qa") or {}).get("results") or []):
            if r.get("name") in names and not matches(r):return False
        for r in (context.get("qa_comparison") or {}).get("checks",[]):
            if r.get("name") in names and ("PASS" in (r.get("before"),r.get("after")) or
                    (r.get("before")=="FAIL" and r.get("baseline_detail")!=rows[0]["detail"])):return False
    new=dict(first,steps=steps())
    auto.Case.model_validate(new)
    archive=dict(before=first,after=new,off_scope=extra,reason="Loss was never measured before overlay timeout",
                 previous_results=deepcopy(rows),previous_comparison=t.get("qa_comparison"))
    state.setdefault("qa_plan_changes",[]).append(archive)
    suite[i]=new
    suite.pop(j)
    state["qa_bindings"].pop(extra["name"],None)
    for row in state.get("qa_coverage",[]):
        if row.get("ticket")==active+1:
            row["cases"]=[dict(name=new["name"],reason="Measure positive lives through loss and verify overlay")]
    for field in ("ticket_qa","qa_comparison","restart_strategy","pre_edit_probe"):
        t.pop(field,None)
    state["log"].append("QA · archived premature loss checks, restart remains a separate ticket")
    return True
