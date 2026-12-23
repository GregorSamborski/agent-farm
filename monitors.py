import os, time, uuid, json
import httpx
from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
import jobs as j
from jobs import s, meta, tasks
from public_sources import collect, parse_url
from monitor_ui import PAGE

watch = s.Table(
    "farm_monitors",
    meta,
    s.Column("id", s.String, primary_key=True),
    s.Column("config", s.JSON, nullable=False),
    s.Column("active", s.Boolean, nullable=False),
    s.Column("due", s.BigInteger, nullable=False),
    s.Column("seen", s.JSON, nullable=False),
)
runs = s.Table(
    "farm_monitor_runs",
    meta,
    s.Column("task", s.String, primary_key=True),
    s.Column("owner", s.String, index=True, nullable=False),
)
w = watch.c
c = tasks.c
r = runs.c
base = "http://ollama:11434/api/"


from typing import Literal


class Spec(BaseModel):
    analyst_limit: int = Field(default=4096, ge=256, le=8192)
    reviewer_limit: int = Field(default=4096, ge=256, le=8192)
    retry_once: bool = True
    reader: Literal["auto", "http", "browser"] = "auto"
    reviewer: str = Field(default="", pattern=r"^[A-Za-z0-9_./:-]{0,120}$")
    review_thinking: bool = False
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=200)
    prompt: str = Field(min_length=1, max_length=1800)
    sources: list[str] = Field(min_length=1, max_length=3)
    model: str = Field(
        default=os.getenv("MODEL", "qwen3:8b"), pattern=r"^[A-Za-z0-9_./:-]{1,120}$"
    )
    minutes: int = Field(default=60, ge=15, le=10080)
    temperature: float = Field(default=0.2, ge=0, le=1)
    thinking: bool = False
    memory: bool = True

    @field_validator("sources")
    @classmethod
    def validate_sources(cls, urls):
        for url in urls:
            parse_url(url)
        return list(dict.fromkeys(urls))

    @field_validator("name", "prompt")
    @classmethod
    def nonempty(cls, v):
        if not v.strip():
            raise ValueError("Blank input")
        return v.strip()


def get(db, key):
    row = db.execute(s.select(watch).where(w.id == key).with_for_update()).first()
    if not row:
        raise HTTPException(404, "Unknown agent")
    return row


def history(key):
    return (
        s.select(tasks)
        .join(runs, r.task == c.id)
        .where(r.owner == key)
        .order_by(c.created.desc(), c.id.desc())
    )


def busy(db, key):
    return db.execute(
        history(key).where(c.status.in_(["queued", "running"])).limit(1)
    ).first()


def enqueue(db, row):
    now = int(time.time())
    key = str(uuid.uuid4())
    db.execute(
        tasks.insert().values(
            id=key,
            agent="monitor",
            text=json.dumps(row.config, ensure_ascii=False),
            created=now,
            status="queued",
            due=0,
            attempts=0,
        )
    )
    db.execute(runs.insert().values(task=key, owner=row.id))
    db.execute(
        watch.update()
        .where(w.id == row.id)
        .values(due=now + 60 * row.config["minutes"])
    )
    return key


def tick():
    with j.engine.begin() as db:
        for row in db.execute(
            s.select(watch)
            .where(w.active.is_(True), w.due <= int(time.time()))
            .with_for_update(skip_locked=True)
        ).all():
            if not busy(db, row.id):
                enqueue(db, row)


import findings
from findings import analyse


def run_monitor(key, text, attempt):
    start = time.monotonic()

    def renew():
        with j.engine.begin() as db:
            if not db.execute(
                tasks.update()
                .where(c.id == key, c.status == "running", c.attempts == attempt)
                .values(due=int(time.time()) + 300)
            ).rowcount:
                raise RuntimeError("Lease lost")

    spec = Spec.model_validate_json(text)
    with j.engine.connect() as db:
        seen = db.scalar(
            s.select(w.seen).join(runs, w.id == r.owner).where(r.task == key)
        )
    if seen is None:
        raise ValueError("Unknown monitor")
    items, errors, count = collect(
        spec.sources, seen if spec.memory else [], spec.reader
    )
    result = dict(
        name=spec.name,
        checked=count,
        new=len(items),
        errors=errors,
        sources=[dict(title=i["title"], url=i["url"]) for i in items],
    )
    if not count:
        return dict(status="failed", result=result, error="All sources failed")
    return findings.process(spec, items, result, renew, start, analyse)


def remember(db, key, hashes):
    if hashes:
        row = get(db, db.scalar(s.select(r.owner).where(r.task == key)))
        db.execute(
            watch.update()
            .where(w.id == row.id)
            .values(seen=(row.seen + hashes)[-5000:])
        )


def mount(app):
    app.version = "0.4.0"
    findings.mount(app)

    @app.get("/studio", response_class=HTMLResponse, include_in_schema=False)
    def studio():
        return PAGE

    @app.get("/monitors")
    def index():
        with j.engine.connect() as db:
            result = []
            for m in db.execute(s.select(watch).order_by(w.id)).all():
                latest = db.execute(history(m.id).limit(1)).first()
                result.append(
                    dict(
                        id=m.id,
                        config=m.config,
                        active=m.active,
                        due=m.due if m.active else None,
                        known=len(m.seen),
                        status=latest.status if latest else "ready",
                        last=latest.created if latest else None,
                    )
                )
            return result

    @app.get("/local-models")
    def models():
        try:
            return [
                x["name"] for x in httpx.get(base + "tags", timeout=3).json()["models"]
            ]
        except Exception:
            return [os.getenv("MODEL", "qwen3:8b")]

    @app.get("/monitors/{key}/runs")
    def logs(key: str):
        with j.engine.connect() as db:
            return [dict(x) for x in db.execute(history(key).limit(50)).mappings()]

    @app.post("/monitors")
    def create(body: Spec):
        key = str(uuid.uuid4())
        with j.engine.begin() as db:
            db.execute(
                watch.insert().values(
                    id=key, config=body.model_dump(), active=False, seen=[], due=0
                )
            )
        return dict(id=key)

    @app.post("/monitors/{key}/edit")
    def edit(key: str, body: Spec):
        with j.engine.begin() as db:
            m = get(db, key)
            if busy(db, key):
                raise HTTPException(409, "Wait for this run to finish.")
            cfg = body.model_dump()
            reset = any(
                cfg[k] != Spec.model_validate(m.config).model_dump()[k]
                for k in (
                    "sources",
                    "prompt",
                    "model",
                    "memory",
                    "reviewer",
                    "reader",
                    "thinking",
                    "review_thinking",
                )
            )
            db.execute(
                watch.update()
                .where(w.id == key)
                .values(
                    config=cfg,
                    seen=[] if reset else m.seen,
                    due=int(time.time()) + 60 * body.minutes,
                )
            )
        return dict(id=key)

    @app.post("/monitors/{key}/{action}")
    def action(key: str, action: str):
        with j.engine.begin() as db:
            m = get(db, key)
            if action in ("start", "pause"):
                db.execute(
                    watch.update()
                    .where(w.id == key)
                    .values(active=action == "start", due=0)
                )
            elif action == "clone":
                key = str(uuid.uuid4())
                db.execute(
                    watch.insert().values(
                        id=key,
                        config={**m.config, "name": m.config["name"][:57] + " (copy)"},
                        active=False,
                        seen=[],
                        due=0,
                    )
                )
            elif busy(db, key):
                raise HTTPException(409, "An execution is already in progress.")
            elif action == "run":
                return dict(task=enqueue(db, m))
            elif action == "delete":
                db.execute(findings.table.delete().where(findings.f.owner == key))
                db.execute(
                    tasks.delete().where(
                        c.id.in_(s.select(r.task).where(r.owner == key))
                    )
                )
                db.execute(runs.delete().where(r.owner == key))
                db.execute(watch.delete().where(w.id == key))
            else:
                raise HTTPException(404, "Unknown action")
        return dict(id=key)
