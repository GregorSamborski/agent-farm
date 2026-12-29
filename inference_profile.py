"""Bounded local inference settings. Never persist prompts, frames or error bodies."""
import base64
import hashlib
import io
import json
import logging
import os
import time

VISION = ("visual_plan", "visual_review")
LEVELS = (8192, 16384, 32768, 65536, 131072)
MESSAGES = {
    "gpu": "GPU memory exhausted. Reduce context or unload other models.",
    "ram": "Insufficient system memory. Free RAM or use a smaller model.",
    "memory": "Memory allocation failed. Device not identified.",
    "context": "Context limit reached. Narrow the task or increase the limit.",
    "limit": "Provider rate limit reached. Wait before retrying.",
    "missing": "Model unavailable. Check the installed model and tag.",
    "timeout": "Model timed out. Check load and the model timeout.",
    "connection": "Model endpoint unavailable. Check the service.",
    "empty": "Empty model response. Check the output budget.",
    "server": "Inference server error. Memory exhaustion is not confirmed.",
}


class VisualCapacity(RuntimeError):
    pass


def classify(status, body=""):
    text=body[:4096].lower()
    if status==429:return "limit"
    if status==404 and "model" in text:return "missing"
    if status in (408,504):return "timeout"
    if any(x in text for x in ("out of memory","failed to allocate","cannot allocate memory",
                                "insufficient memory","requires more system memory","not enough memory")):
        if any(x in text for x in ("cuda","hipmalloc","rocm","vram","gpu","metal device")):return "gpu"
        if any(x in text for x in ("system memory","host memory","cpu buffer","system ram")):return "ram"
        return "memory"
    if any(x in text for x in ("context length exceeded","exceeds the context","context window",
                                "prompt too long","input length exceeds")):return "context"
    return "server" if status>=500 else None


def notify(state,model,stage,kind,action,ctx=0,status=None):
    if state is None:return
    row=dict(model=model,stage=str(stage),kind=kind,message=MESSAGES[kind],
             action=action,context=ctx,status=status)
    events=state.setdefault("resource_events",[])
    events.append(row)
    del events[:-16]
    state.setdefault("log",[]).append(f"Resource · {model} · {stage} · {kind} · {action}")


def key(model,stage,count):
    node=os.getenv("FARM_HARDWARE_PROFILE","default")
    return hashlib.sha256(json.dumps([node,model,stage,count]).encode()).hexdigest()


def profile(identity,settings=None):
    import jobs as j
    table=j.inference_profiles
    try:
        with j.engine.begin() as db:
            if settings is None:
                return db.execute(j.s.select(table.c.settings).where(
                    table.c.id==identity,table.c.updated>int(time.time())-30*86400)).scalar() or {}
            from sqlalchemy.dialects import postgresql,sqlite
            insert=sqlite.insert if db.dialect.name=="sqlite" else postgresql.insert
            values=dict(settings=settings,updated=int(time.time()))
            db.execute(insert(table).values(id=identity,**values).on_conflict_do_update(
                index_elements=[table.c.id],set_=values))
    except j.s.exc.SQLAlchemyError:
        logging.warning("Inference profile unavailable")
    return {}


def resize(images,width):
    from PIL import Image
    out=[]
    for encoded in images:
        with Image.open(io.BytesIO(base64.b64decode(encoded,validate=True))) as im:
            if im.width*im.height>4000000:raise ValueError("Oversized visual frame")
            im.thumbnail((width,width),Image.Resampling.LANCZOS)
            buf=io.BytesIO()
            im.convert("RGB").save(buf,"JPEG",quality=85)
            out.append(base64.b64encode(buf.getvalue()).decode())
    return out


def configure(b,args,stage,state):
    opt=args["options"]
    msg=args["messages"][-1]
    count=len(msg.get("images",[]))
    identity=key(b.model,stage,count)
    prior=profile(identity) if state is not None else {}
    ceiling=b.context_tokens
    estimate=sum(len(m["content"].encode()) for m in args["messages"])//2+512+count*512
    if stage in VISION:
        opt["num_predict"]=min(opt["num_predict"],2048)
    need=estimate+opt["num_predict"]
    floor=next((x for x in LEVELS if x>=need),LEVELS[-1])
    target={"architecture":32768,"review":32768,"guard_review":32768,
            "assign":16384,"assess":16384,"qa_plan":8192,"qa_scope":8192,
            "coverage":8192,"visual_plan":8192,"visual_review":8192,
            "delegate":8192,"arbitrate":8192,"ws_tool":8192}.get(stage,ceiling)
    if stage in ("recovery","diagnose") and b.adaptive:target=16384
    prior_ctx=prior.get("context",target)
    ctx=min(ceiling,max(floor,min(target,prior_ctx)))
    opt["num_ctx"]=ctx
    opt["num_predict"]=min(opt["num_predict"],ctx//2)
    width=prior.get("width",0)
    if count and width in (640,448):
        msg["images"]=resize(msg["images"],width)
    if state is not None:
        state.setdefault("log",[]).append(f"Context · {stage} · {ctx} · {count} images · width {width or 'original'}"+(" · saved profile" if prior else ""))
    return identity,floor,width


def reduce_load(args,floor,width):
    opt=args["options"]
    smaller=[x for x in LEVELS if floor<=x<opt["num_ctx"]]
    if smaller:
        opt["num_ctx"]=min(smaller)
        return width,"Reduced context to "+str(opt["num_ctx"])
    msg=args["messages"][-1]
    if msg.get("images") and width!=448:
        width=448 if width else 640
        msg["images"]=resize(msg["images"],width)
        return width,f"Reduced frames to {width}px"
    return width,None
