"""Last-ticket escalation. No earlier assertion is edited or silently waived."""
import re
import qa_baseline as base
import automatic_qa as auto
import ticket_qa as tq


class Accepted(Exception):
    """Continue through the normal guarded publication path."""


def inherited(state):
    cases=state.get("qa_cases") or []
    rows=state.get("qa_results") or []
    comparison=state.get("qa_comparison") or {}
    pairs=comparison.get("checks",[])
    done={t["task"] for t in state["tickets"] if t["status"]=="done"}
    if (not cases or len(cases)!=len(rows) or len(cases)!=len(pairs)
            or comparison.get("suite")!=base.fingerprint(cases)
            or comparison.get("head")!=state.get("workspace_head")
            or len({c["name"] for c in cases})!=len(cases)):
        return {}
    outstanding={}
    for c,r,p in zip(cases,rows,pairs):
        name=c["name"]
        if name!=r.get("name") or name!=p.get("name") or p.get("after")!=r.get("status"):return {}
        if r["status"]=="PASS":continue
        detail=r.get("detail")
        if (state.get("qa_bindings",{}).get(name) not in done or not detail or
                detail!=p.get("baseline_detail") or p.get("before")!=r["status"]):return {}
        if r["status"]=="FAIL":
            if p.get("transition")!="FAIL_TO_FAIL":return {}
        elif not (r["status"]=="UNVERIFIED" and p.get("baseline_kind")==r.get("failure_kind")=="test"):
            return {}
        outstanding[name]=[r["status"],detail]
    return outstanding if len(outstanding)<len(cases) else {}


def approval(s):
    candidate=s.get("workspace_checkpoint",{}).get("candidate") or {}
    tickets=s.get("tickets") or []
    if (s.get("build_outcome")!="READY_FOR_REVIEW" or not candidate.get("checksum")
            or not tickets or tickets[-1]["status"]!="active"
            or any(t["status"]!="done" for t in tickets[:-1])
            or tickets[-1].get("repair_pending") or not s.get("worker_suite_ready")):
        return None
    issues=inherited(s)
    if not issues:return None
    return dict(checksum=candidate["checksum"],suite=base.fingerprint(s["qa_cases"]),
                head=s["workspace_head"],issues=issues)


def verify(s,approval,report,prior):
    if (report.get("issues") or not report.get("qa_results")
            or len(report["qa_results"])!=len(s["qa_cases"])
            or approval["head"]!=s["workspace_head"]
            or approval["checksum"]!=s["workspace_checkpoint"]["candidate"]["checksum"]
            or approval["suite"]!=base.fingerprint(s["qa_cases"])
            or not prior or len(prior[1])!=len(s["qa_cases"])):
        raise tq.Blocked("Approval cancelled: incomplete or changed browser evidence")
    remaining=inherited(s)
    if any(r["status"]!="PASS" for r in s["qa_results"]):
        if not remaining or any(approval["issues"].get(k)!=v for k,v in remaining.items()):
            raise tq.Blocked("Approval cancelled: new or changed QA failure")
        for i,row in enumerate(report["qa_results"]):
            if row.get("status")!="PASS" and base.compact(row)!=prior[1][i]:
                raise tq.Blocked("Approval cancelled: changed browser trace")
    notes=["Operator accepted pending changes after browser recheck. Automated review not completed."]
    notes.extend(f"{status} {name}: {detail}" for name,(status,detail) in remaining.items())
    s.setdefault("review_notes",[]).extend(notes)
    s["operator_acceptance"]=dict(approval,remaining=remaining)
    s["log"].extend(notes)


def probe(s,bundle,entry,game,progress):
    # Independent diagnostic only. Verify each sibling, retaining the original test.
    for case,row in zip(s["qa_cases"],s["qa_results"]):
        if row["status"]!="UNVERIFIED":continue
        step=case["steps"][-1]
        trace=(row.get("trace") or [{}])[-1]
        count=trace.get("matched",0)
        selector=step.get("selector","")
        if not (step["action"]=="rect" and trace.get("step")==len(case["steps"])
                and trace.get("selector")==selector and re.fullmatch(r"\.[a-zA-Z_][\w-]*",selector)
                and isinstance(count,int) and 2<=count<=6 and len(case["steps"])+count<=13
                and "rect requires one match" in row.get("detail","")):continue
        steps=case["steps"][:-1]+[dict(step,selector=f"{selector}:nth-child({i} of {selector})")
                                  for i in range(1,count+1)]
        check=dict(case,steps=steps)
        try:
            auto.Case.model_validate(check)
            result=auto.run_browser(bundle,game,entry,[check],progress)
            rows=result.get("qa_results") or []
            status=rows[0].get("status") if len(rows)==1 and not result.get("issues") else "UNVERIFIED"
        except (RuntimeError,ValueError):
            status="UNVERIFIED"
        note=f"Diagnostic only: {case['name']} · {count} separate rect checks · {status}"
        s["log"].append(note)
        return note
    return ""


def compact(s):
    summary={k:s[k] for k in ("name","workspace_head","build_outcome","pause_reason","seconds","repairs",
        "autonomy","delegation","rescue_pool","final_review_panel","qa_comparison","qa_bindings","outcome_warnings","passed") if k in s}
    summary["compact_export"]=True
    if s.get("workspace_final"):summary["workspace_final"]=s["workspace_final"]
    summary["log"]=[str(line)[:450] for line in (s.get("log") or [])[-55:]]
    summary["provider_switches"]=(s.get("provider_switches") or [])[-8:]
    summary["tickets"]=[{k:t.get(k) for k in ("task","owner","status","total_tries")} for t in (s.get("tickets") or []) if isinstance(t,dict)]
    for row,t in zip(summary["tickets"],(t for t in s.get("tickets",[]) if isinstance(t,dict))):
        if t.get("final_review_panels"):
            history=t["final_review_panels"]
            row["final_review_panels"]=[next((p for p in history if p["id"]==t.get("active_final_panel")),history[-1])]
    summary["qa_results"]=[{k:r.get(k) for k in ("name","status","detail","failure_kind")} for r in (s.get("qa_results") or []) if isinstance(r,dict)]
    summary["qa_cases"]=[c for c in (s.get("qa_cases") or []) if isinstance(c,dict) and any(r["name"]==c["name"] and r["status"]!="PASS" for r in summary["qa_results"])]
    cp=s.get("workspace_checkpoint") or {}
    summary["checkpoint"]={k:cp.get(k) for k in ("head","repairs","seconds","phase")}
    return summary
