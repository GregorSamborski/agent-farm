from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from jobs import agents, engine, meta, tasks, c, s, submit


@asynccontextmanager
async def startup(app):
    meta.create_all(engine)
    import farm_stats
    farm_stats.backfill(engine)
    yield


app = FastAPI(title="Agent Farm", version="0.1.0", lifespan=startup)


class Request(BaseModel):
    agent: str
    text: str = Field(min_length=1, max_length=4000)


@app.get("/health")
def health():
    with engine.connect() as db:
        db.execute(s.select(1))
    return {"agents": list(agents)}


@app.post("/tasks", status_code=202)
def create(body: Request):
    if body.agent not in agents or not body.text.strip():
        raise HTTPException(422, "Unknown agent or empty text")
    return {"id": submit(body.agent, body.text)}


@app.get("/tasks")
def history():
    with engine.connect() as db:
        return [
            dict(r)
            for r in db.execute(
                s.select(c.id, c.agent, c.status, c.created)
                .order_by(c.created.desc())
                .limit(50)
            ).mappings()
        ]


@app.get("/tasks/{key}")
def get(key: str):
    with engine.connect() as db:
        row = (
            db.execute(
                s.select(
                    c.id, c.agent, c.status, c.created, c.attempts, c.result, c.error, c.text
                ).where(c.id == key)
            )
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(404, "Unknown task")
    data=dict(row)
    text=data.pop("text")
    if data["agent"]=="developer" and not data.get("result"):
        import json
        try:
            brief=json.loads(text)
            data["selected_team"]={k:brief[k] for k in ("zero_budget","manager","model","alternate","third",
                "reviewer","diagnostician","architect","qa_model","panel","audit","name","prompt","kind","workspace",
                "minutes","repairs","restarts","thinking","team_rules","operation","skip_blocked",
                "lock_html","game","lives","verbose","adaptive","smart_route","explore","profile","prefer_loaded","auto_split","evidence_review","specialize","experiment","parallel_edits") if isinstance(brief,dict) and k in brief}
        except (ValueError,TypeError):
            pass
    if data["agent"]=="developer" and data.get("result"):
        data["result"].pop("snapshots",None)
        if data["status"]=="running":
            import time
            data["server_now"]=time.time()
    return data

from farm_panel import mount_panel
mount_panel(app)

from cockpit import mount
mount(app)
import monitors
monitors.mount(app)

import benchmark
benchmark.mount(app)

import model_admin
model_admin.mount(app)
import developer
developer.mount(app)
import build_control
build_control.mount(app)
import farm_workspace
farm_workspace.mount(app)
import build_metrics
app.version = build_metrics.VERSION

@app.get("/statistics")
def statistics_page():
    from fastapi.responses import HTMLResponse
    from statistics_ui import PAGE
    return HTMLResponse(PAGE)

@app.get("/statistics/data")
def statistics_data(days:int=0):
    import farm_stats
    if days not in (0,7,30):raise HTTPException(422,"Choose 0, 7 or 30 days")
    import jobs
    report = farm_stats.report(engine,days)
    report["measurements"] = build_metrics.report(engine,jobs.build_measurements,days)
    return report

import workspace_queue
workspace_queue.mount(app)
