"""Workspace scheduling. Learn only from recorded developer attempts."""
import json
from collections import defaultdict

WRITES=("ws_edit","ws_lines")
FAST=("ws_read","ws_tool","delegate","arbitrate")
CAPS=dict(ws_read=1024,ws_tool=512,delegate=1024,arbitrate=1024,
          ws_edit=8192,ws_lines=8192,recovery=8192,diagnose=8192)
PLAN=" Split independent features into small runnable stages with observable checks. Target one focused patch per stage. Preserve every requirement and dependency. Avoid standalone reports."

def reduced(mode,modes,fast=False):
    if mode in (None,"off"):return mode
    if not fast and "low" in modes:return "low"
    return next((m for m in ("off","low") if m in modes),mode)

def configure(b,args,plan,mode,modes,state):
    opt=args["options"]
    ceiling=min(b.output_tokens or 16384,b.context_tokens//2)
    if plan not in WRITES+("recovery","diagnose"):
        mode=reduced(mode,modes,plan in FAST)
    target=CAPS.get(plan,4096)
    if plan in WRITES and getattr(b,"_repair",False):target=16384
    # Rough text estimate only. Vision embeddings vary between runners.
    for msg in args["messages"]:
        if msg["role"]=="user":
            msg["content"]=json.dumps(json.loads(msg["content"]),ensure_ascii=False,separators=(",",":"))
    size=sum(len(m["content"].encode()) for m in args["messages"])
    estimate=size//3+256
    available=b.context_tokens-estimate
    cap=min(ceiling,target,max(512,available))
    opt["num_predict"]=cap
    if state is not None:
        state.setdefault("log",[]).append(f"Budget · {b.model} · {plan} · ~{estimate} text in · {cap} max out · {mode or 'default'}")
        state.get("activity",{}).update(thinking=mode)
    if available<512 and size>4*b.context_tokens:
        raise BudgetError("Estimated prompt too large. Narrow the task or increase context.")
    return mode,min(ceiling,max(512,available),target*2)

class BudgetError(InterruptedError):pass

def history(key,models):
    import farm_stats,jobs
    return farm_stats.samples(farm_stats.runs(jobs.engine,exclude=key),models)

from farm_stats import rank

def explore(state,used,leader):
    import random
    candidates=[x for x in state["dev_board"] if x["model"] not in used]
    if not state.get("explore") or len(candidates)<2:return leader
    roll=random.random()
    if roll<.8:return leader
    reason="random"
    if roll<.95:
        reason="least tried"
        fewest=min(x["tries"] for x in candidates)
        candidates=[x for x in candidates if x["tries"]==fewest]
    pick=random.choice(candidates)["model"]
    state["log"].append("Exploration · "+reason+" · "+pick)
    return pick

def meter(state,actor):
    row=next((x for x in state.get("model_usage",[]) if x["model"]==actor),{})
    return {k:row.get(k,0) for k in ("input","output","measured","eval_ns","load_duration")}

def delta(state,actor,before):
    now=meter(state,actor)
    diff={k:v-before.get(k,0) for k,v in now.items()}
    return dict(tokens=diff["input"]+diff["output"],measured=diff["measured"],
                eval_ns=diff["eval_ns"],load=diff["load_duration"]/1e9)

def experience(state,models,past,speed):
    rows=past+state.get("dev_attempts",[])
    board=rank(models,rows,speed)
    if not state.get("specialize"):return board
    skill=state.get("specialty","Coding")
    tables={}
    for category in ("Coding","Debugging","Repair"):
        samples=[x for x in rows if x.get("skill")==category and not x.get("ab")]
        tables[category]=rank(models,samples,speed)
    state["skill_tables"]=tables
    for row in board:
        own=next(x for x in tables[skill] if x["model"]==row["model"])
        weight=own["tries"]/(own["tries"]+2)
        row["score"]=round((1-weight)*row["score"]+weight*own["score"],2)
    return sorted(board,key=lambda x:(-x["score"],-x["speed"]))

def choose(state,models,past,speed,used):
    board=experience(state,models,past,speed)
    state["dev_board"]=board
    return next((x["model"] for x in board if x["model"] not in used),board[0]["model"])

def record(state,models,past,speed,actor,seconds,ok,step,mode,metrics=None,first=True,area=None):
    previous=next((x for x in reversed(state.get("dev_attempts",[])) if x["step"]==step),None)
    rescue=bool(ok and not first and previous and not previous["ok"] and previous["model"]!=actor)
    state.setdefault("dev_attempts",[]).append(dict(model=actor,seconds=round(seconds,2),
        ok=ok,step=step,thinking=mode,first=first,rescue=rescue,area=area,**(metrics or {}),skill=state.get("specialty","Coding")))
    state["dev_board"]=experience(state,models,past,speed)

def apply_profile(b):
    if b.profile=="fast":
        return b.model_copy(update=dict(tool_rounds=min(1,b.tool_rounds),self_review=False,delegation=False))
    if b.profile=="quality":
        return b.model_copy(update=dict(self_review=True))
    return b

def loaded(context):
    import httpx
    try:
        response=httpx.get("http://ollama:11434/api/ps",timeout=1,trust_env=False)
        response.raise_for_status()
        result=set()
        for item in response.json()["models"]:
            if not isinstance(item,dict):continue
            size=item.get("context_length")
            if size is not None and (type(size)!=int or size<context):continue
            if type(item.get("size_vram"))!=int or item["size_vram"]<=0:continue
            for key in ("name","model"):
                if isinstance(item.get(key),str):result.add(item[key])
        return result
    except (httpx.HTTPError,ValueError,TypeError,KeyError):
        return None

def prefer(b,state,used,leader):
    if not b.prefer_loaded:return leader
    margin={"fast":8,"balanced":4,"quality":0}[b.profile]
    board=[x for x in state["dev_board"] if x["model"] not in used]
    if len(board)<2 or board[0]["model"]!=leader:return leader
    near=[x for x in board if board[0]["score"]-x["score"]<=margin+1e-6]
    if len(near)<2:return leader
    active=loaded(b.context_tokens)
    if active is None:
        state["log"].append("Ollama status unavailable · using developer ranking")
        return leader
    pick=next((x for x in near if x["model"] in active),None)
    if not pick:return leader
    selected=pick["model"]
    state["warm_picks"]=state.get("warm_picks",0)+1
    if selected!=leader:state["warm_overrides"]=state.get("warm_overrides",0)+1
    state["log"].append(f"Loaded developer · {selected} ({pick['score']} pts) · leader {leader} ({board[0]['score']} pts)")
    return selected
