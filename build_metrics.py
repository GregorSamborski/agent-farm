"""One meter per Developer child process, shared by parallel proposal threads."""
import logging
import os
import threading
import time
from collections import defaultdict
from statistics import median

import sqlalchemy as sa

VERSION = "0.30.7"
_active = None


def schema(meta):
    return sa.Table(
        "build_measurements", meta,
        sa.Column("task", sa.String, primary_key=True),
        sa.Column("attempt", sa.Integer, primary_key=True),
        sa.Column("started", sa.BigInteger, nullable=False, index=True),
        sa.Column("data", sa.JSON, nullable=False),
    )


def run(build, key, text, attempt):
    global _active
    if os.getenv("FARM_MEASUREMENTS", "1").strip().lower() in ("0", "false", "off", "no"):
        return build(key, text, attempt)
    import json
    started = time.monotonic()
    data = dict(version=VERSION, started=int(time.time()), calls=0, errors=0,
                input=0, output=0, request_ms=0, load_ns=0, load_samples=0,
                eval_ns=0, eval_samples=0, token_samples=0)
    _active = (threading.Lock(), data)
    try:
        outcome = build(key, text, attempt)
    finally:
        _active = None
    if outcome and outcome.get("status") in ("done", "paused", "failed"):
        data["kind"] = "Workspace" if json.loads(text).get("workspace") else "Developer"
        data["wall_ms"] = round((time.monotonic() - started) * 1000)
        outcome["_measurement"] = data
    return outcome


def record(response, started, body=None):
    active = _active
    if active is None:
        return
    lock, data = active
    elapsed = round((time.monotonic() - started) * 1000)
    ok = response is not None and response.is_success
    try:
        if body is None:
            body = response.json() if ok else {}
    except (ValueError, TypeError):
        body = {}
    if not isinstance(body, dict):
        body = {}
    with lock:
        data["calls"] += 1
        data["errors"] += int(not ok)
        data["request_ms"] += elapsed
        for src, dst in (("prompt_eval_count", "input"), ("eval_count", "output"),
                         ("load_duration", "load_ns"), ("eval_duration", "eval_ns")):
            value = body.get(src)
            if type(value) is int and value >= 0:
                data[dst] += value
                if dst.endswith("_ns"):
                    data[dst[:-3] + "_samples"] += 1
        if any(type(body.get(k)) is int and body[k] > 0
               for k in ("prompt_eval_count", "eval_count")):
            data["token_samples"] += 1


def save(db, table, key, attempt, status, measurement, result):
    if not measurement:
        return
    try:
        with db.begin_nested():
            data = dict(measurement, status=status,
                        passed=status == "done" and result.get("passed") is True)
            db.execute(table.insert().values(task=key, attempt=attempt,
                                             started=data.pop("started"), data=data))
    except Exception:
        logging.exception("Could not save build measurement for %s", key)


def report(engine, table, days):
    query = sa.select(table).order_by(table.c.started.desc(), table.c.task.desc(),
                                      table.c.attempt.desc())
    if days:
        query = query.where(table.c.started >= int(time.time()) - days * 86400)
    groups = defaultdict(list)
    recent = []
    with engine.connect() as db:
        for task, attempt, started, data in db.execute(query):
            groups[data["version"], data["kind"]].append(data)
            if len(recent) < 30:
                recent.append(dict(data, task=task, attempt=attempt, started=started))
    rows = []
    for (version, kind), runs in groups.items():
        passed = [r for r in runs if r["passed"]]
        def middle(key):
            return median(r[key] for r in passed) if passed else None
        rows.append(dict(version=version, kind=kind, runs=len(runs), passed=len(passed),
                         paused=sum(r["status"] == "paused" for r in runs),
                         wall_ms=middle("wall_ms"), calls=middle("calls"),
                         input=middle("input"), output=middle("output"),
                         token_samples=middle("token_samples")))
    return dict(versions=rows, recent=recent)
