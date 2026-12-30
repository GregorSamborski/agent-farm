import os
import time
import uuid
import httpx
from celery import Celery
import sqlalchemy as s
from agents import offer, summary

agents = {"summary": summary.run, "offer": offer.run}
queue = Celery("farm", broker=os.getenv("BROKER", "memory://"))
queue.conf.worker_prefetch_multiplier = 1
engine = s.create_engine(
    os.getenv("TEST_DB")
    or s.URL.create(
        "postgresql+psycopg",
        username="farm",
        password=os.environ["DB_PASSWORD"],
        host="db",
        database="farm",
    ),
    pool_pre_ping=True,
)
import build_metrics
meta = s.MetaData()
build_measurements = build_metrics.schema(meta)
inference_profiles = s.Table("inference_profiles",meta,
    s.Column("id",s.String,primary_key=True),s.Column("settings",s.JSON,nullable=False),
    s.Column("updated",s.BigInteger,nullable=False))
tasks = s.Table(
    "tasks",
    meta,
    s.Column("id", s.String, primary_key=True),
    s.Column("agent", s.String, nullable=False),
    s.Column("text", s.Text, nullable=False),
    s.Column("status", s.String, nullable=False),
    s.Column("created", s.BigInteger, nullable=False),
    s.Column("due", s.BigInteger, nullable=False),
    s.Column("attempts", s.Integer, nullable=False),
    s.Column("result", s.JSON),
    s.Column("error", s.String),
)
c = tasks.c
work_queues=s.Table("workspace_build_queues",meta,
    s.Column("workspace",s.String,primary_key=True),
    s.Column("data",s.JSON,nullable=False))
model_runs=s.Table("model_run_stats",meta,
    s.Column("run_id",s.String,primary_key=True),
    s.Column("created",s.BigInteger,nullable=False,index=True),
    s.Column("data",s.JSON,nullable=False))


import model_catalog
import sys
model_catalog.register(sys.modules[__name__])


def submit(agent, text):
    key = str(uuid.uuid4())
    with engine.begin() as db:
        db.execute(
            tasks.insert().values(
                id=key,
                agent=agent,
                text=text,
                status="queued",
                created=int(time.time()),
                due=0,
                attempts=0,
            )
        )
    return key


def dispatch():
    now = int(time.time())
    with engine.begin() as db:
        pending = (
            s.select(c.id)
            .where(c.status.in_(["queued", "running"]), c.due <= now)
            .order_by(c.created)
            .limit(20)
            .with_for_update(skip_locked=True)
        )
        keys = list(db.scalars(pending))
        import build_control
        send_keys = []
        for key in keys:
            stopped = db.execute(s.select(tasks).where(c.id==key,c.agent=="developer",
                c.error==build_control.STOP)).first()
            if stopped:
                build_control.finish_stop(db,stopped)
                continue
            send_keys.append(key)
            db.execute(
                tasks.update().where(c.id == key).values(status="queued", due=now + 300)
            )
    for key in send_keys:
        execute.delay(key)


@queue.task
def execute(key):
    with engine.begin() as db:
        row = db.execute(
            tasks.update()
            .where(c.id == key, c.status == "queued")
            .values(
                status="running", due=int(time.time()) + 300, attempts=c.attempts + 1
            )
            .returning(c.agent, c.text, c.attempts)
        ).first()
    if not row:
        return
    try:
        if row.attempts > 3:
            raise RuntimeError("Retry limit")
        if row.agent == "developer":
            import build_control
            values = build_control.execute_build(key,row.text,row.attempts)
        elif row.agent == "benchmark":
            # A pre-upgrade queue can still contain retired jobs.
            values = dict(status="failed", result=None, error="Benchmark retired in 0.29.10")
        elif row.agent == "monitor":
            from monitors import run_monitor

            values = run_monitor(key, row.text, row.attempts)
        else:
            values = dict(status="done", result=agents[row.agent](row.text), error=None)
    except Exception as exc:
        retry = isinstance(exc, httpx.TransportError) or (
            isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code >= 500
        )
        reason = type(exc).__name__
        if isinstance(exc, ModuleNotFoundError):
            reason += " " + str(exc.name)
        if isinstance(exc, httpx.HTTPStatusError):
            reason += " " + str(exc.response.status_code)
        values = dict(
            status="queued" if retry and row.attempts < 3 else "failed",
            due=int(time.time()) + 10,
            error=reason,
        )
    measurement=values.pop("_measurement",None)
    restart=values.pop("_restart",None)
    cards = values.pop("_cards", [])
    hashes = values.pop("_remember", [])
    with engine.begin() as db:
        if row.agent=="developer":
            import build_control
            current=db.execute(s.select(tasks).where(c.id==key,c.status=="running",
                c.attempts==row.attempts).with_for_update()).first()
            if not current:
                return
            if current.error==build_control.STOP:
                build_control.finish_stop(db,current)
                return
        if restart:
            paused=db.scalar(s.select(c.error).where(c.id==key).with_for_update())=="Pause requested"
            if paused:
                values["result"].pop("next_team",None)
                values["result"]["log"].append("Automatic restart cancelled by user")
                values.update(status="paused",error=None)
                restart=None
            else:
                child=str(uuid.uuid4())
                values["result"]["restart_id"]=child
                values["result"]["log"].append("Automatic restart queued · "+child[:8])
        saved = db.execute(
            tasks.update()
            .where(c.id == key, c.status == "running", c.attempts == row.attempts)
            .values(**values)
        )
        if saved.rowcount and row.agent=="developer" and values["status"] in ("done","paused","failed"):
            build_metrics.save(db,build_measurements,key,row.attempts,values["status"],
                               measurement,values.get("result") or {})
            import farm_stats
            farm_stats.save(db,key,current.created,values.get("result") or current.result)
            import workspace_queue
            workspace_queue.finish(db,current,values["status"],values.get("result") or {})
        if saved.rowcount and restart:
            db.execute(tasks.insert().values(id=child,agent="developer",text=restart,
                       status="queued",created=int(time.time()),due=0,attempts=0))
        if saved.rowcount and cards:
            from findings import save

            save(db, key, cards)
        if saved.rowcount and hashes:
            from monitors import remember

            remember(db, key, hashes)
