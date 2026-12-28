"""Stop a single Developer build without killing Celery or shared Ollama."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from fastapi import HTTPException
import jobs as j
import build_metrics
from jobs import c, s, tasks

STOP = "Force stop requested"


def finish_stop(db, row):
    state = dict(row.result or json.loads(row.text))
    for key in ("activity","draft","pending","next_team","restart_id"):
        state.pop(key,None)
    state.get("workspace_checkpoint",{}).pop("candidate",None)
    import farm_stats
    farm_stats.save(db,row.id,row.created,state)
    import workspace_queue
    workspace_queue.finish(db,row,"paused",state)
    state.update(passed=False, pause_origin="force_stop", pause_reason="Stopped by user")
    state.setdefault("log",[]).append("Force stopped by user. Unfinished changes discarded.")
    db.execute(tasks.update().where(c.id==row.id).values(
        status="paused",error=None,result=state))


def mount(app):
    @app.post("/projects/{key}/force-stop")
    def force_stop(key: str):
        with j.engine.begin() as db:
            row=db.execute(s.select(tasks).where(c.id==key,c.agent=="developer")
                           .with_for_update()).first()
            if not row:
                raise HTTPException(404,"Unknown build")
            if row.status=="queued":
                finish_stop(db,row)
                return {"status":"paused"}
            if row.status!="running":
                raise HTTPException(409,"Build no longer active")
            db.execute(tasks.update().where(c.id==key).values(error=STOP))
            return {"status":"stopping"}


def active(key, attempt, heartbeat=False):
    with j.engine.begin() as db:
        match=(c.id==key,c.status=="running",c.attempts==attempt,c.error.is_distinct_from(STOP))
        if heartbeat:
            return bool(db.execute(tasks.update().where(*match).values(due=int(time.time())+300)).rowcount)
        return bool(db.scalar(s.select(c.id).where(*match)))


def execute_build(key,text,attempt):
    # In-memory SQLite test fixtures cannot be shared with a child process.
    if j.engine.dialect.name=="sqlite" and j.engine.url.database in (None,"",":memory:"):
        import developer
        return build_metrics.run(developer.build,key,text,attempt)
    if not active(key,attempt):
        return {}
    with tempfile.TemporaryFile() as result:
        process=subprocess.Popen([sys.executable,"-m","build_control",key,str(attempt)],
            stdin=subprocess.DEVNULL,stdout=result,start_new_session=True)
        try:
            beat=time.monotonic()+30
            while True:
                try:
                    code=process.wait(timeout=0.6)
                    break
                except subprocess.TimeoutExpired:
                    renew=time.monotonic()>=beat
                    if not active(key,attempt,renew):
                        return {}
                    if renew:
                        beat=time.monotonic()+30
            if code:
                raise RuntimeError("Developer subprocess exited")
            result.seek(0)
            return json.load(result)
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid,signal.SIGTERM)
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGKILL)
                    process.wait()
                except ProcessLookupError:
                    process.wait()


if __name__=="__main__":
    import contextlib
    key,attempt=sys.argv[1],int(sys.argv[2])
    with contextlib.redirect_stdout(sys.stderr):
        import developer
        with j.engine.connect() as db:
            text=db.scalar(s.select(c.text).where(c.id==key,c.attempts==attempt))
        outcome=build_metrics.run(developer.build,key,text,attempt) if active(key,attempt) else {}
    json.dump(outcome,sys.stdout)
