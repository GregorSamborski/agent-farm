"""Versioned workspace worker checkpoints stored in the existing job result."""
from hashlib import sha256
import json
import math
from ticket_qa import Blocked

FORMAT=1


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def resume(state,head,repairs):
    cp=state.get("workspace_checkpoint")
    if cp is None:
        return float(state.get("seconds",0)),repairs
    if not isinstance(cp,dict) or cp.get("format")!=FORMAT or cp.get("head")!=head:
        raise Blocked("Unsupported or mismatched workspace checkpoint")
    remaining=cp.get("repairs")
    seconds=cp.get("seconds")
    if type(remaining)!=int or not 0<=remaining<=repairs or type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<0:
        raise Blocked("Invalid checkpoint budget")
    if "candidate" in cp:
        item=cp["candidate"]
        active=next(((i,t) for i,t in enumerate(state["tickets"],1) if t.get("status")!="done"),None)
        if not active or not isinstance(item,dict) or not isinstance(item.get("body"),dict) or digest(item["body"])!=item.get("checksum"):
            raise Blocked("Invalid pending candidate")
        n,t=active
        body=item["body"]
        if (body.get("head")!=head or body.get("ticket")!=identity(n,t) or
            t.get("status")!="active" or body.get("actor")!=t.get("owner")):
            raise Blocked("Pending candidate does not match active ticket")
    return seconds,remaining


def identity(number,ticket):
    return digest([number,ticket["kind"],ticket["task"],ticket["check"],ticket.get("directive")])


def stamp(state,head,seconds,repairs,phase):
    cp=state.setdefault("workspace_checkpoint",{})
    cp.update(format=FORMAT,head=head,seconds=seconds,repairs=repairs,phase=phase[:160])


def save(state,head,number,ticket,actor,patch,reads,numbered,diff):
    # Store only source coordinates. Reconstruct the read windows from the
    # verified base rather than persisting full source excerpts in job JSON.
    body=dict(head=head,ticket=identity(number,ticket),actor=actor,numbered=numbered,
              edits=patch.model_dump(),diff=digest(diff),
              reads=[(r["path"],r["offset"],len(r["text"])) for r in reads])
    state["workspace_checkpoint"]["candidate"]=dict(body=body,checksum=digest(body))


def discard(state):
    state.get("workspace_checkpoint",{}).pop("candidate",None)


def overlay(root,stage,paths,worker,locked):
    """Derive a cumulative, checked diff against the last accepted commit."""
    import difflib
    files={}
    patches=[]
    for path in sorted(set(paths)):
        if not worker.allowed(path) or (locked and path.lower().split("/")[-1]=="index.html"):
            raise ValueError("Protected file: "+path)
        base=worker.ws.target(root,path)
        old=base.read_bytes().decode("utf-8") if base.exists() else ""
        new=worker.ws.target(stage,path).read_bytes().decode("utf-8")
        if old==new:continue
        if not new.strip() or len(new.encode())>worker.ws.LIMIT or "\x00" in new:
            raise ValueError("Invalid accumulated file: "+path)
        oldlines,newlines=old.splitlines(True),new.splitlines(True)
        offsets=[0]
        for line in oldlines:offsets.append(offsets[-1]+len(line))
        changes=[(offsets[i],offsets[j],"".join(newlines[k:l]))
                 for op,i,j,k,l in difflib.SequenceMatcher(None,oldlines,newlines).get_opcodes() if op!="equal"]
        files[path]=dict(before=digest(old) if base.exists() else None,after=digest(new),changes=changes)
        patches.extend(difflib.unified_diff(oldlines,newlines,
                       "old/"+path,"new/"+path,n=2))
    diff="".join(patches)
    if not diff or len(diff)>16000:
        raise ValueError("Accumulated change empty or too large. Keep repair focused.")
    return files,diff


def save_overlay(state,head,number,ticket,actor,files,diff):
    """Only worker-produced, already validated files enter the snapshot."""
    body=dict(head=head,ticket=identity(number,ticket),actor=actor,overlay=files,diff=digest(diff))
    state["workspace_checkpoint"]["candidate"]=dict(body=body,checksum=digest(body))


def rebuild_overlay(body,root,worker,locked):
    edits=[]
    reads=[]
    for path,item in sorted(body["overlay"].items()):
        if not worker.allowed(path):raise ValueError("Invalid pending path")
        base=worker.ws.target(root,path)
        old=base.read_bytes().decode("utf-8") if base.exists() else ""
        if item["before"]!=(digest(old) if base.exists() else None):raise ValueError("Pending base changed")
        new=old
        edge=len(old)
        for start,end,replacement in reversed(item["changes"]):
            if type(start)!=int or type(end)!=int or not 0<=start<=end<=edge:
                raise ValueError("Invalid pending edit span")
            new=new[:start]+replacement+new[end:]
            edge=start
        if digest(new)!=item["after"]:raise ValueError("Changed overlay file")
        reads.append(dict(path=path,offset=0,text=old))
        edits.append(worker.Edit.model_construct(path=path,search=old,replace=new))
    # The server created this overlay from already validated range/exact edits.
    # Whole replacements are internal replay, never an input format for models.
    patch=worker.Patch.model_construct(edits=edits)
    outputs,diff=worker.edit_files(root,reads,patch,locked,full=True)
    if digest(diff)!=body["diff"]:raise ValueError("Changed overlay result")
    windows=[dict(path=p,offset=0,text=text[:3000]) for p,text in list(outputs.items())[:4]]
    return windows,None,windows,outputs,diff


def rebuild(state,root,worker,locked):
    body=state["workspace_checkpoint"]["candidate"]["body"]
    try:
        if "overlay" in body:return rebuild_overlay(body,root,worker,locked)
        reads=[]
        for path,offset,length in body["reads"]:
            if not worker.allowed(path) or offset<0 or length<0:raise ValueError("Invalid source window")
            source=worker.ws.target(root,path).read_bytes().decode()
            if offset+length>len(source):raise ValueError("Source window changed")
            reads.append(dict(path=path,offset=offset,text=source[offset:offset+length]))
        if body["numbered"]:
            patch=worker.RangePatch.model_validate(body["edits"])
            snippets=worker.numbered_reads(root,reads)
            outputs,diff=worker.line_patch(root,snippets,patch,locked)
        else:
            patch=worker.Patch.model_validate(body["edits"])
            snippets=reads
            outputs,diff=worker.edit_files(root,reads,patch,locked)
        if digest(diff)!=body["diff"]:raise ValueError("Changed patch result")
        return reads,patch,snippets,outputs,diff
    except (ValueError,TypeError,KeyError,IndexError,OSError,SyntaxError) as exc:
        raise Blocked("Cannot reproduce checkpoint candidate; no changes committed") from exc


ROLES = ("model","alternate","third","manager","reviewer","architect","qa_model","diagnostician")


def fork(state, brief, source, mode):
    """Continue a server-owned snapshot. Never accept edits or a plan from the client."""
    from copy import deepcopy
    from fastapi import HTTPException
    saved=deepcopy(state)
    head=brief.workspace_head
    cp=saved.get("workspace_checkpoint")
    tickets=saved.get("tickets")
    if (not head or saved.get("workspace_head")!=head or saved.get("workspace")!=brief.workspace
            or not isinstance(cp,dict) or not isinstance(tickets,list) or not tickets):
        raise HTTPException(409,"Checkpoint or work branch changed. Open the latest build.")
    try:
        if saved.get("commits") and saved["commits"][-1]["id"]!=head:
            raise ValueError
        elapsed,left=resume(saved,head,brief.repairs)
        step,ticket=next((i,t) for i,t in enumerate(tickets,1) if t["status"]!="done")
        if ticket["status"] not in ("pending","active") or not ticket["task"] or not ticket["check"]:
            raise ValueError
    except (Blocked,ValueError,TypeError,KeyError,AttributeError,IndexError,StopIteration) as exc:
        raise HTTPException(409,"Checkpoint incomplete, damaged or no unfinished ticket.") from exc
    if mode=="resume" and elapsed>=brief.minutes*60:
        raise HTTPException(409,"Time budget exhausted. Use Retry step to renew it.")
    event=dict(source=source,mode=mode,step=step,phase=cp.get("phase",""),seconds=elapsed,
               repairs=left,previous_reason=saved.get("pause_reason",""),
               previous_restarts=saved.pop("restart_history",[]))
    saved.setdefault("manual_history",[]).append(event)
    if mode=="retry":
        import farm_team
        farm_team.migrate_hidden_text(saved,tickets,saved.get("qa_cases",[]))
        farm_team.migrate_relative_literal(saved,tickets,saved.get("qa_cases",[]))
        farm_team.migrate_selector_mismatch(saved,tickets,saved.get("qa_cases",[]))
        import loss_evidence
        loss_evidence.migrate(saved,tickets,saved.get("qa_cases",[]))
        discard(saved)
        stamp(saved,head,0,brief.repairs,"Retry current step")
        import qa_semantics
        # A retry normally forgets current results. Retain the evidence of a
        # malformed generated action/value until the checkpoint migration can
        # distinguish that failure from a real product defect and archive it.
        malformed=(saved.get("qa_candidate_planning") and not ticket.get("operator_qa") and
                   any(saved.get("qa_bindings",{}).get(case.get("name"))==ticket["task"]
                       and qa_semantics.aliases(case,ticket)
                       for case in saved.get("qa_cases",[])[saved.get("qa_previous",0):]))
        for field in ("syntax_rejections","pre_edit_probe","loop_guard","loop_next","qa_plan_attempted","qa_recovery","qa_rejected_draft",
                      "compared","ticket_qa","visual_results","qa_comparison"):
            if malformed and field in ("ticket_qa","qa_comparison"):continue
            ticket.pop(field,None)
        if ticket.get("total_tries",0)>=2:ticket["subdivision_requested"]=True
        ticket.update(tries=0,total_tries=0)
        saved.pop("empty_writes",None)
        saved["seconds"]=0
    pool=[m for m in (brief.model,brief.alternate,brief.third) if m]
    changed=[role for role in ROLES if saved.get(role,"")!=getattr(brief,role,"")]
    if changed:
        event["team_changes"]=changed
        saved["log"].append("Resume team changed · "+", ".join(changed))
        if ticket.get("repair_pending",{}).get("model") not in pool:
            ticket.pop("repair_pending",None)
        strategy=ticket.get("qa_strategy",{})
        if strategy.get("slot") in changed:
            ticket.pop("qa_strategy",None)
            ticket.pop("qa_plan_attempted",None)
    if mode=="retry":
        ticket.pop("repair_pending",None)
        ticket.pop("final_recheck",None)
    for t in tickets:
        if t["status"]!="done" and t.get("owner") not in pool:
            if t is ticket and "candidate" in cp:
                # The original author is part of the checksummed candidate identity.
                # Reassign only after validating and reconstructing that candidate.
                continue
            slot=next((k for k in ("model","alternate","third") if saved.get(k)==t.get("owner")),"model")
            t["owner"]=getattr(brief,slot) or brief.model
    # An explicit Resume may reconsider local transport availability; preserve the evidence and provider cooldowns.
    saved.pop("transport_unavailable",None)
    saved.update(brief.model_dump())
    saved.update(passed=False,issues=[],_manual_resume=mode)
    for field in ("build_outcome","outcome_warnings","last_write_model","pause_reason","activity","failure_trace","restart_id","_worker_resume"):
        saved.pop(field,None)
    saved.setdefault("log",[]).append(f"Manual {mode} · {source[:8]} · step {step} · {event['phase']}")
    return saved
