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
meta = s.MetaData()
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
        for key in keys:
            db.execute(
                tasks.update().where(c.id == key).values(status="queued", due=now + 300)
            )
    for key in keys:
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
            import developer
            values = developer.build(key,row.text,row.attempts)
        elif row.agent == "benchmark":
            import benchmark
            values = benchmark.execute(key, row.text, row.attempts)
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
    restart=values.pop("_restart",None)
    cards = values.pop("_cards", [])
    hashes = values.pop("_remember", [])
    with engine.begin() as db:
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
        if saved.rowcount and restart:
            db.execute(tasks.insert().values(id=child,agent="developer",text=restart,
                       status="queued",created=int(time.time()),due=0,attempts=0))
        if saved.rowcount and cards:
            from findings import save

            save(db, key, cards)
        if saved.rowcount and hashes:
            from monitors import remember

            remember(db, key, hashes)
