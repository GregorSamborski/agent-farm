"""Transient, opt-in Developer output and most recent Chromium capture.

The existing Redis broker carries bounded snapshots, not a second build log.
A viewer lease is scoped to the task and attempt. Observability must never
change model results, browser evidence, checkpoints or build acceptance.
"""
import json
import os
import time
import uuid
from functools import lru_cache

from redis import Redis
from redis.exceptions import RedisError
from redis.retry import Retry
from redis.backoff import NoBackoff

WATCH_TTL=25
OUTPUT_TTL=45
PREVIEW_TTL=900
MAX_TEXT=32000
MAX_IMAGE=600000


@lru_cache(maxsize=4)
def connection(url):
    return Redis.from_url(url,decode_responses=True,socket_connect_timeout=.25,socket_timeout=.25,
                          retry=Retry(NoBackoff(),0))


def store():
    url=os.getenv("BROKER","")
    return connection(url) if url.startswith(("redis://","rediss://")) else None


def key(job,kind):
    return f"farm:live:{job[0]}:{job[1]}:{kind}"


def get(job,kind):
    try:
        db=store()
        return db.get(key(job,kind)) if db is not None else None
    except (RedisError,ValueError,OSError):
        return None


def put(job,kind,value,ttl):
    try:
        db=store()
        if db is not None:return bool(db.set(key(job,kind),value,ex=ttl))
    except (RedisError,ValueError,OSError):
        pass
    return False


def delete(job,*kinds):
    try:
        db=store()
        if db is not None:db.delete(*(key(job,k) for k in kinds))
    except (RedisError,ValueError,OSError):
        pass


def watch(job,enabled):
    if not enabled:
        delete(job,"watch","output","last")
        return False
    existing=get(job,"watch")
    token=existing or uuid.uuid4().hex
    if not put(job,"watch",token,WATCH_TTL):return False
    if existing:
        # Keep a waiting request observable through long load/prefill/thinking.
        # EXPIRE never overwrites a newer worker snapshot.
        try:
            db=store()
            if db is not None:
                for kind in ("output","last"):db.expire(key(job,kind),OUTPUT_TTL)
        except (RedisError,ValueError,OSError):pass
    return True


def decoded(job,kind):
    try:return json.loads(get(job,kind) or "null")
    except (ValueError,TypeError):return None


class Observer:
    def __init__(self,job,token,b,state,streamed):
        self.job,self.token=job,token
        self.last=0
        self.closed=False
        self.started=time.monotonic()
        activity=(state or {}).get("activity") or {}
        slot=getattr(b,"_think_slot",None)
        roles=dict(model="Developer",alternate="Developer",third="Developer",manager="Foreman",
                   manager_backup="Foreman",reviewer="Reviewer",qa_model="QA",
                   vision_model="Vision QA",architect="Architect",diagnostician="Diagnostician")
        self.row=dict(id=uuid.uuid4().hex,model=b.model,role=roles.get(slot,activity.get("role") or "Developer"),
                      label=activity.get("label",""),streamed=streamed,phase="waiting",
                      text="",chars=0,elapsed=0,started_at=time.time())
        self.publish(force=True)

    def publish(self,force=False):
        now=time.monotonic()
        if self.closed or (not force and now-self.last<.8):return
        self.last=now
        if get(self.job,"watch")!=self.token:
            self.closed=True
            return
        self.row["elapsed"]=round(now-self.started,1)
        if not put(self.job,"output",json.dumps(dict(self.row,lease=self.token)),OUTPUT_TTL):
            self.closed=True

    def chunk(self,text):
        if self.closed:return
        first=self.row["chars"]==0
        self.row["phase"]="generating"
        self.row["chars"]+=len(text)
        self.row["text"]=(self.row["text"]+text)[-MAX_TEXT:]
        self.publish(force=first)

    def complete(self,response):
        if self.closed:return
        if not response.is_success:
            self.failed("HTTP "+str(response.status_code))
            return
        try:
            data=response.json()
            msg=data.get("message") or {}
            text=msg.get("content")
            if isinstance(text,str):
                self.row.update(text=text[-MAX_TEXT:],chars=len(text))
            n,ns=data.get("eval_count"),data.get("eval_duration")
            if type(n) is int and n>=0:self.row["tokens"]=n
            if type(n) is int and n>=0 and type(ns) is int and ns>0:
                self.row["tokens_per_second"]=round(1e9*n/ns,1)
            if msg.get("tool_calls") and not self.row["text"]:
                self.row["note"]="Structured tool reply (no text)"
            self.row["phase"]="received"
        except (ValueError,TypeError,AttributeError,OverflowError):
            self.row["phase"]="received"
        self.publish(force=True)
        if not self.closed and self.row["text"]:
            put(self.job,"last",json.dumps(dict(self.row,lease=self.token)),OUTPUT_TTL)

    def failed(self,reason):
        self.row.update(phase="error",note=reason)
        self.publish(force=True)


def observer(b,state,streamed):
    if state is None or state.get("parallel_trial"):return None
    import developer as d
    context=getattr(d,"call_job",None)
    job=context.get() if context is not None else None
    if not job:return None
    token=get(job,"watch")
    return Observer(job,token,b,state,streamed) if token else None


def capture(job,report,state):
    """Select the most recent available actual frame, including failed cases."""
    if not job or not isinstance(report,dict) or (state or {}).get("parallel_trial"):return
    def valid(image):
        return isinstance(image,str) and image.startswith("/9j/") and len(image)<=MAX_IMAGE
    image,label=None,None
    for field,title in (("image","Page preview"),("after","After interaction")):
        if valid(report.get(field)):image,label=report[field],title
    rows=report.get("qa_results")
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,dict):continue
        frames=row.get("frames")
        for frame in frames if isinstance(frames,list) else []:
            if isinstance(frame,dict) and valid(frame.get("image")):
                image,label=frame["image"],"Visual QA frame"
        if valid(row.get("failure_image")):
            image,label=row["failure_image"],"Browser check failed"
    if image:
        if report.get("issues"):label+=" (browser issues)"
        activity=(state or {}).get("activity") or {}
        put(job,"preview",json.dumps(dict(id=uuid.uuid4().hex,image=image,label=label,
            actor=activity.get("actor","Chromium"),captured=time.time())),PREVIEW_TTL)


def snapshot(job,preview_id=""):
    token=get(job,"watch")
    output=decoded(job,"output") if token else None
    if not isinstance(output,dict) or output.get("lease")!=token:output=None
    if output:
        output.pop("lease",None)
        if output.get("phase") in ("waiting","generating") and isinstance(output.get("started_at"),(int,float)):
            output["elapsed"]=max(output.get("elapsed",0),round(time.time()-output["started_at"],1))
    last=decoded(job,"last") if token else None
    if not isinstance(last,dict) or last.get("lease")!=token:last=None
    if last:last.pop("lease",None)
    preview=decoded(job,"preview")
    data=dict(attempt=job[1],enabled=bool(token),output=output,last=last)
    if isinstance(preview,dict) and preview.get("id")!=preview_id:data["preview"]=preview
    return data


def mount(app):
    from fastapi import HTTPException
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel
    import jobs as j

    class Preference(BaseModel):
        enabled:bool
        attempt:int

    def active(task):
        with j.engine.connect() as db:
            row=db.execute(j.s.select(j.c.status,j.c.attempts).where(j.c.id==task,j.c.agent=="developer")).first()
        if row is None:raise HTTPException(404,"Unknown Developer build")
        return row.status,(task,row.attempts)

    def reply(job,preview_id):
        return JSONResponse(snapshot(job,preview_id),headers={"Cache-Control":"no-store"})

    @app.get("/projects/{task}/live")
    def read(task:str,preview_id:str=""):
        _,job=active(task)
        return reply(job,preview_id)

    @app.post("/projects/{task}/live")
    def update(task:str,preference:Preference,preview_id:str=""):
        status,job=active(task)
        if preference.attempt==job[1] and (not preference.enabled or status=="running"):
            watch(job,preference.enabled)
        return reply(job,preview_id)
