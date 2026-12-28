"""A durable list of follow-up workspace builds. Serialise writes on the workspace row."""
import json,time,uuid
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel,Field
import jobs as j
from jobs import s,c,tasks,work_queues as table

class Change(BaseModel):
    action:Literal["add","edit","up","down","remove","pause","resume"]
    version:int=Field(ge=0)
    item:str=""
    source:str=""
    prompt:str=Field(default="",max_length=2500)
    priority:Literal["high","normal","low"]="normal"

def lock(db,space):
    from farm_workspace import spaces
    if not db.scalar(s.select(spaces.c.id).where(spaces.c.id==space).with_for_update()):
        raise HTTPException(404,"Unknown workspace")

def read(db,space):
    return db.scalar(s.select(table.c.data).where(table.c.workspace==space)) or dict(
        version=0,items=[],paused=False,reason="",active="",latest="")

def write(db,space,q):
    q["version"]+=1
    if q["version"]==1:
        db.execute(table.insert().values(workspace=space,data=q))
    else:
        db.execute(table.update().where(table.c.workspace==space).values(data=q))

def public(q):
    return dict(q,items=[dict(id=x["id"],priority=x["priority"],source=x["source"],
        prompt=x["brief"]["prompt"],model=x["brief"]["model"]) for x in q["items"]])

def active(db,space):
    ids=[k for k,text in db.execute(s.select(c.id,c.text).where(c.agent=="developer",
        c.status.in_(("running","queued")))) if json.loads(text).get("workspace")==space]
    if len(ids)>1:raise HTTPException(409,"Wait for overlapping builds to finish")
    return ids[0] if ids else ""

def check_direct(db,space):
    # Caller already holds the workspace lock via baseline.
    if active(db,space):raise HTTPException(409,"Workspace busy. Use Follow-up queue instead.")
    q=read(db,space)
    if q["items"] and not q["paused"]:raise HTTPException(409,"Workspace queue is active")

def launch(db,q,head):
    item=q["items"].pop(0)
    brief=dict(item["brief"],workspace_head=head)
    key=item["id"]
    db.execute(tasks.insert().values(id=key,agent="developer",text=json.dumps(brief,ensure_ascii=False),
        status="queued",created=int(time.time()),due=0,attempts=0))
    q.update(active=key,latest=key,reason="")

def finish(db,row,status,result):
    space=json.loads(row.text).get("workspace")
    if not space:return
    lock(db,space)
    q=read(db,space)
    if q["active"]!=row.id:return
    q.update(active="",latest=row.id)
    if status!="done" or row.error=="Pause requested" or not result.get("passed") or not result.get("workspace_head"):
        q.update(paused=True,reason="Previous build stopped or failed. Review work before continuing.")
    elif q["items"] and not q["paused"]:
        launch(db,q,result["workspace_head"])
    write(db,space,q)

def change(db,space,cmd):
    from developer import Brief
    lock(db,space)
    q=read(db,space)
    if q["version"]!=cmd.version:raise HTTPException(409,"Queue changed. Refresh and retry.")
    items=q["items"]
    action=cmd.action
    if action in ("add","edit") and len(cmd.prompt.strip())<3:raise HTTPException(422,"Enter a task description")
    if action=="add":
        row=db.execute(s.select(c.text,c.status).where(c.id==cmd.source,c.agent=="developer")).first()
        if not row:raise HTTPException(404,"Build not found")
        b=Brief.model_validate_json(row.text)
        if b.workspace!=space or b.parent or b.audit or b.operation!="auto":
            raise HTTPException(409,"Select a build in this workspace")
        b.prompt=cmd.prompt.strip()
        b.cards=[]
        b.workspace_head=b.retry_of=b.recovery_note=""
        items.append(dict(id=str(uuid.uuid4()),brief=b.model_dump(),source=cmd.source,priority=cmd.priority))
        if not q["active"] and not active(db,space) and row.status in ("failed","paused") and not q["paused"]:
            q.update(paused=True,reason="Source build stopped. Review work before continuing.")
    elif action=="pause":
        q.update(paused=True,reason="Paused by user. Current build continues.")
    elif action=="resume":
        q.update(paused=False,reason="")
    else:
        i=next((i for i,x in enumerate(items) if x["id"]==cmd.item),None)
        if i is None:raise HTTPException(409,"Task already started or removed")
        if action=="remove":items.pop(i)
        elif action=="edit":
            items[i]["priority"]=cmd.priority
            items[i]["brief"]["prompt"]=cmd.prompt.strip()
        else:
            k=i+(-1 if action=="up" else 1)
            if not 0<=k<len(items) or items[k]["priority"]!=items[i]["priority"]:
                raise HTTPException(409,"Reorder within one priority or edit priority")
            items[i],items[k]=items[k],items[i]
    items.sort(key=lambda x:("high","normal","low").index(x["priority"]))
    if items and not q["paused"]:
        q["active"]=active(db,space)
        if not q["active"]:
            from workspace_build import baseline
            launch(db,q,baseline(db,space)[2])
    write(db,space,q)
    return public(q)

def mount(app):
    @app.get("/workspaces/{space}/queue")
    def queue_status(space:str):
        with j.engine.connect() as db:
            q=read(db,space)
            if not q["active"]:q["active"]=active(db,space)
            return public(q)

    @app.post("/workspaces/{space}/queue")
    def queue_change(space:str,cmd:Change):
        with j.engine.begin() as db:return change(db,space,cmd)
