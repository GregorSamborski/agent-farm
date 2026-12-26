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


def rebuild(state,root,worker,locked):
    body=state["workspace_checkpoint"]["candidate"]["body"]
    try:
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
