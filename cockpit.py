"""Agent Farm dashboard and persistent conversations."""

from pathlib import Path
import os
import time
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from threading import Lock

import httpx
from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from jobs import engine, meta, s, tasks
from cockpit_ui import PAGE

MODEL = os.getenv("MODEL", "qwen3:8b")
BASE = "http://ollama:11434/api/"
turns = s.Table(
    "conversation_turns",
    meta,
    s.Column("id", s.Integer, primary_key=True),
    s.Column("thread", s.String(36), index=True, nullable=False),
    s.Column("question", s.Text, nullable=False),
    s.Column("answer", s.Text, nullable=False),
    s.Column("model", s.String, nullable=False),
    s.Column("rate", s.Float),
    s.Column("created", s.BigInteger, nullable=False),
)
t = turns.c
gate = Lock()


def installed_models():
    try:
        response = httpx.get(BASE + "tags", timeout=6)
        response.raise_for_status()
        return list(dict.fromkeys(
            m["name"] for m in response.json()["models"]
            if "cloud" not in m["name"].lower() and not m.get("remote_host")
        ))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Cannot read local models. Check Ollama and refresh.")


class Message(BaseModel):
    model: str | None = Field(default=None, min_length=1, max_length=256)
    thread: uuid.UUID | None = None
    text: str = Field(min_length=1, max_length=4000)


def read(path, unit=1):
    try:
        return round(int(path.read_text().strip()) / unit, 1)
    except (OSError, ValueError):
        return None


def hardware():
    result = {}
    try:
        ram = {
            line.split(":")[0]: int(line.split()[1])
            for line in Path("/proc/meminfo").read_text().splitlines()
            if line.startswith(("MemTotal:", "MemAvailable:"))
        }
        result.update(
            ram=round((ram["MemTotal"] - ram["MemAvailable"]) / 1048576, 1),
            total=round(ram["MemTotal"] / 1048576, 1),
        )

        def ticks():
            nums = list(
                map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9])
            )
            return sum(nums), nums[3] + nums[4]

        a, b = ticks()
        time.sleep(0.2)
        x, y = ticks()
        if x > a:
            result["cpu"] = round(100 * (1 - (y - b) / (x - a)), 1)
    except (OSError, ValueError, KeyError, IndexError):
        pass
    for card in Path("/sys/class/drm").glob("card[0-9]*"):
        if "-" in card.name:
            continue
        dev = card / "device"
        total = read(dev / "mem_info_vram_total", 2**30)
        if not total:
            continue
        result.update(
            vtotal=total,
            vram=read(dev / "mem_info_vram_used", 2**30),
            gpu=read(dev / "gpu_busy_percent"),
        )
        for hw in dev.glob("hwmon/hwmon*"):
            result.update(
                temp=read(hw / "temp1_input", 1000),
                hot=read(hw / "temp2_input", 1000),
                power=read(hw / "power1_average", 1000000),
            )
        break
    return result


def rows(query):
    with engine.connect() as db:
        return [dict(row) for row in db.execute(query).mappings()]


def mount(app):
    app.version = "0.2.0"

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home():
        return HTMLResponse(PAGE, headers={"Cache-Control": "no-store"})

    @app.get("/overview")
    def overview():
        c = tasks.c
        stats = rows(s.select(c.status, s.func.count().label("n")).group_by(c.status))
        out = dict(
            hardware=hardware(),
            counts={r["status"]: r["n"] for r in stats},
            model=MODEL,
            online=False,
            loaded=[],
        )
        try:
            resp = httpx.get(BASE + "ps", timeout=2)
            resp.raise_for_status()
            out.update(online=True, loaded=[m["name"] for m in resp.json()["models"]])
        except (httpx.HTTPError, KeyError, ValueError):
            pass
        return out

    @app.get("/threads")
    def threads():
        groups = (
            s.select(
                t.thread,
                s.func.min(t.id).label("first_id"),
                s.func.max(t.id).label("last_id"),
            )
            .group_by(t.thread)
            .subquery()
        )
        return rows(
            s.select(t.thread, s.func.substr(t.question, 1, 55).label("title"))
            .join(groups, t.id == groups.c.first_id)
            .order_by(groups.c.last_id.desc())
        )

    @app.get("/threads/{key}")
    def thread(key: uuid.UUID):
        return rows(s.select(turns).where(t.thread == str(key)).order_by(t.id))

    @app.get("/chat/models")
    def chat_models():
        return {"models": installed_models(), "default": MODEL}

    @app.post("/chat")
    def chat(body: Message):
        if not body.text.strip():
            raise HTTPException(422, "Empty message")
        if not gate.acquire(False):
            raise HTTPException(
                409, "Another chat reply is in progress. Try again shortly."
            )
        try:
            selected = body.model or MODEL
            if body.model is not None and selected not in installed_models():
                raise HTTPException(
                    422, "Model unavailable. Refresh models and choose another."
                )
            is_oss = "gpt-oss" in selected.lower()
            key = str(body.thread or uuid.uuid4())
            past = rows(
                s.select(t.question, t.answer)
                .where(t.thread == key)
                .order_by(t.id.desc())
                .limit(8)
            )
            now = datetime.now(ZoneInfo("Europe/Warsaw")).isoformat(timespec="minutes")
            messages = [
                dict(
                    role="system",
                    content=f"You are a local assistant. Reply in the language of the user. Current time in Warsaw at request start: {now}. You have no browser or tools.",
                )
            ]
            budget = 9500 - len(body.text)
            history = []
            for row in past:
                budget -= len(row["question"]) + len(row["answer"])
                if budget < 0:
                    break
                history.insert(
                    0,
                    [
                        dict(role="user", content=row["question"]),
                        dict(role="assistant", content=row["answer"]),
                    ],
                )
            for pair in history:
                messages.extend(pair)
            messages.append(dict(role="user", content=body.text))
            try:
                resp = httpx.post(
                    BASE + "chat",
                    timeout=180,
                    json=dict(
                        model=selected,
                        messages=messages,
                        stream=False,
                        think="low" if is_oss else False,
                        options=dict(num_predict=4096 if is_oss else 1024),
                    ),
                )
                resp.raise_for_status()
                data = resp.json()
                answer = data["message"]["content"].strip()
                if not answer:
                    raise ValueError()
                if data.get("done_reason") == "length":
                    answer += "\n[Output limit reached]"
            except (httpx.HTTPError, KeyError, ValueError, AttributeError, TypeError):
                raise HTTPException(
                    502, "No reply from Ollama. Check the model and retry."
                )
            elapsed = data.get("eval_duration")
            values = dict(
                thread=key,
                question=body.text,
                answer=answer,
                model=selected,
                created=int(time.time()),
                rate=(
                    round(data.get("eval_count", 0) * 1e9 / elapsed, 1)
                    if elapsed
                    else None
                ),
            )
            with engine.begin() as db:
                db.execute(turns.insert().values(**values))
            return values
        finally:
            gate.release()
