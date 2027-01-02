"""Workspace recovery pool. Discovery is local to the worker and the active job."""
import time,json
from pydantic import ValidationError
from inference_profile import VisualCapacity
import httpx
from starlette.exceptions import HTTPException
import external_models as ext
import delegation


def scope(b):
    return getattr(b,"rescue_pool","team") if getattr(b,"workspace",None) and getattr(b,"autonomy",False) else "team"


def catalog(b,state):
    if scope(b) not in ("all","local"):return []
    zero=getattr(b,"zero_budget",False) or ext.enforced()
    try:
        from cockpit import installed_models
        local=[m for m in installed_models() if delegation.local(m)]
    except (ImportError,OSError,RuntimeError,ValueError,httpx.HTTPError,HTTPException):
        local=[]
        state.setdefault("log",[]).append("Recovery · local catalogue unavailable")
    remote=ext.models(zero) if scope(b)=="all" else []
    return list(dict.fromkeys(m for m in local+remote if m and len(m)<=160 and not m.endswith((":cloud","-cloud"))))


def developers(b,state,assigned):
    import qa_guard
    if scope(b)=="team":return delegation.available(b,state,list(dict.fromkeys(assigned)))
    return delegation.available(b,state,qa_guard.available(state,list(dict.fromkeys([*assigned,*catalog(b,state)]))))


def retryable(exc):
    if isinstance(exc,(ext.ProviderFailure,httpx.TransportError,ValidationError,json.JSONDecodeError,VisualCapacity)):return True
    if isinstance(exc,httpx.HTTPStatusError):
        return exc.response.status_code in (400,401,403,404,408,429) or exc.response.status_code>=500
    return isinstance(exc,ValueError) and str(exc).startswith(("Empty model response","Output truncated","Invalid model response","Invalid native tool reply","Model rejected thinking control","Thinking control unavailable","Ollama: ","Incomplete Ollama stream"))

def record_failure(state,model,exc,plan):
    """Shared inference failure policy; callers choose their permitted identities."""
    if isinstance(exc,ext.ProviderFailure):delegation.suspend(state,exc)
    elif isinstance(exc,httpx.TransportError):delegation.transport_failure(state,model,exc,plan)
    elif isinstance(exc,ValueError) and str(exc).startswith("Incomplete Ollama stream"):
        delegation.transport_failure(state,model,httpx.ReadError("Incomplete Ollama stream"),plan)
    else:state.setdefault("rate_limit_until",{})[model]=time.time()+45
    state.setdefault("log",[]).append(f"Model unavailable · {model} · {type(exc).__name__}")


def invoke(b,state,instruction,data,plan,call,role,vision=False):
    """Retry a failed inference only. A negative review is a successful inference."""
    import visual_qa
    primary=b.model
    author=state.get("workspace_checkpoint",{}).get("candidate",{}).get("body",{}).get("actor")
    models=[primary]
    state.setdefault("log",[])
    attempted=set()
    calls=0
    last=None
    while models and calls<4:
        model=models.pop(0)
        if not model or model in attempted:continue
        attempted.add(model)
        if model!=primary and role not in ("developer","model") and model==author:continue
        if model!=primary and role=="developer" and state.get("empty_writes",{}).get(model,0)>=2:continue
        if not delegation.available(b,state,[model]):
            if model!=primary:continue
            last=ext.ProviderFailure(model,"provider cooling down")
        else:
            if vision and model!=primary and (not delegation.local(model) or not visual_qa.supports_vision(model)):continue
            cfg=b if model==primary else b.model_copy(update={"model":model})
            if vision:visual_qa.visual_transport(cfg,data,plan)
            if model!=primary:
                event=dict(stage=str(plan),role=role,primary=primary,backup=model)
                state.setdefault("provider_switches",[]).append(event)
                state["log"].append(f"Fallback · {role} · {primary} to {model} · {plan}")
                if state.get("activity"):state["activity"]["actor"]=model
            try:
                calls+=1
                payload=data
                if ext.external(model) and isinstance(data,dict):
                    payload={k:v for k,v in data.items() if k not in
                             ("source_context","compatible_recovery_history","compatible_history_rule")}
                reply=call(cfg,instruction,payload,plan)
                if isinstance(reply,str) and not reply.strip():raise ValueError("Empty model response")
                if role=="developer" and plan in ("ws_edit","ws_lines"):
                    if isinstance(reply,str):
                        from workspace_build import Patch,RangePatch
                        (Patch if plan=="ws_edit" else RangePatch).model_validate_json(reply)
                    state["last_write_model"]=model
                return reply
            except (ext.ProviderFailure,httpx.HTTPError,ValueError,VisualCapacity) as exc:
                if not retryable(exc):raise
                last=exc
                record_failure(state,model,exc,plan)
        if model==primary:
            enabled=catalog(b,state)
            explicit=getattr(b,"fallbacks",{}).get(role,[])
            assigned=[getattr(b,k,"") for k in ("alternate","third","model","reviewer","manager","qa_model","diagnostician","manager_backup")]
            permitted=set(enabled)
            if scope(b)=="local" and any(ext.external(m) for m in explicit):
                permitted.update(ext.models(getattr(b,"zero_budget",False)))
            models=list(dict.fromkeys([m for m in explicit if m in permitted or delegation.local(m)]+
                [m for m in assigned if m and (m in enabled or (not enabled and delegation.local(m)))]+enabled))
    if last:raise last
    raise InterruptedError("No compatible model available for "+str(plan))


def finish(outcome):
    """Keep scheduler status compatible and expose a separate user-facing result."""
    state=outcome["result"]
    reason=state.get("pause_reason") or ""
    checkpoint=state.get("workspace_checkpoint",{})
    pending=bool(checkpoint.get("candidate"))
    warnings=[]
    if outcome["status"]=="done" and (state.get("passed") or state.get("operator_acceptance")):
        warnings=[str(x.get("name","Unverified scenario") if isinstance(x,dict) else x)[:180] for x in (state.get("qa_skipped") or [])]
        warnings.extend(str(x)[:180] for x in state.get("review_notes",[]))
        label="DONE_WITH_WARNINGS" if warnings else "DONE"
    elif outcome["status"]=="failed":label="FAILED"
    elif any(x in reason.lower() for x in ("force stop","pause requested","paused by","operator pause","pause after")):
        label="PAUSED"
    elif (pending and (state.get("workspace_final") or {}).get("decision")=="unsure"
          and reason.startswith("Final review needs operator review")):
        label="READY_FOR_REVIEW"
    elif pending and reason.startswith("QA · browser test requires review"):
        label="READY_FOR_REVIEW"
    elif not pending and not state.get("completed") and ("repair budget exhausted" in reason.lower() or "time budget exhausted" in reason.lower()):
        label="FAILED"
    else:label="BLOCKED"
    state.update(build_outcome=label,outcome_warnings=warnings[:20])
    return outcome
