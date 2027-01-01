"""Public Ollama library and authenticated provider discovery. No inference."""
from html.parser import HTMLParser
import os
import re
from urllib.parse import unquote, urlsplit

import httpx
import external_models as ext

PROVIDERS = {"claude": ext.CLAUDE, "gemini": ext.GEMINI,
             "freeai": ext.FREEAI, "external": ext.PREFIX}
LOCAL = r"[A-Za-z0-9][A-Za-z0-9_.-]*"


def local_name(name):
    return (len(name) <= 140 and "cloud" not in name.lower()
            and bool(re.fullmatch(LOCAL + "(?::" + LOCAL + ")?", name)))


class Links(HTMLParser):
    def __init__(self, family):
        super().__init__()
        self.family = family
        self.names = {}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        path = unquote(dict(attrs).get("href") or "").removeprefix("https://ollama.com")
        if not path.startswith("/library/"):
            return
        name = path[9:].rstrip("/")
        if local_name(name) and (name.partition(":")[0] == self.family if self.family else ":" not in name):
            self.names[name] = None


def library(family=""):
    if family and (not local_name(family) or ":" in family):
        raise ValueError
    url = "https://ollama.com/library" + ("/" + family + "/tags" if family else "")
    response = httpx.get(url, timeout=12, trust_env=False, follow_redirects=False)
    response.raise_for_status()
    parser = Links(family)
    parser.feed(response.text)
    if not parser.names:
        raise ValueError
    return list(parser.names)


def discover(provider):
    """Called only on the worker. Return raw IDs, never headers or full responses."""
    prefix = PROVIDERS[provider]
    _, setting, base = ext.connection(prefix)
    key = os.getenv(setting, "").strip()
    if not key:
        return [], "Set " + setting + " on the worker and recreate it."
    headers = {"Authorization": "Bearer " + key}
    params = {}
    if prefix == ext.GEMINI:
        base = "https://generativelanguage.googleapis.com/v1beta"
        headers = {"x-goog-api-key": key}
        params["pageSize"] = 100
    if prefix == ext.CLAUDE:
        headers["anthropic-version"] = "2026-10-21"
    names = set()
    for _ in range(20):
        response = httpx.get(base + "/models", headers=headers, params=dict(params),
                             timeout=10, trust_env=False, follow_redirects=False)
        if not response.is_success:
            return [], f"Provider HTTP {response.status_code}. Check credentials and model listing support."
        page = response.json()
        google = prefix == ext.GEMINI
        for item in page["models" if google else "data"]:
            if google and "generateContent" not in item.get("supportedGenerationMethods", []):
                continue
            name = item["name"].removeprefix("models/") if google else item["id"]
            if ext.valid_id(name) and ext.text_model(prefix + name) and key not in name:
                names.add(name)
        if google and page.get("nextPageToken"):
            params["pageToken"] = page["nextPageToken"]
        elif prefix == ext.CLAUDE and page.get("has_more"):
            params["after_id"] = page["last_id"]
        else:
            return sorted(names), "" if names else "No eligible IDs returned."
    return sorted(names), "Showing the first 20 pages."


def register(jobs):
    """Share selections between API and worker using the existing database."""
    s = jobs.s
    table = s.Table("provider_catalogs", jobs.meta,
        s.Column("provider", s.String, primary_key=True),
        s.Column("data", s.JSON, nullable=False))
    jobs.catalogs = table

    def enabled():
        with jobs.engine.connect() as db:
            rows = db.execute(s.select(table.c.provider, table.c.data))
            return [PROVIDERS[p] + name for p, data in rows if p in PROVIDERS
                    for name in data.get("enabled", []) if ext.valid_id(name)]

    ext.saved_models = enabled

    @jobs.queue.task(name="farm.catalog.refresh", ignore_result=True)
    def refresh(provider, ticket):
        try:
            names, error = discover(provider)
        except Exception:
            names, error = [], "Catalog unavailable. Check network and provider settings."
        with jobs.engine.begin() as db:
            match = table.c.provider == provider
            data = db.scalar(s.select(table.c.data).where(match).with_for_update())
            if data and data.get("ticket") == ticket:
                data.update(ticket="", error=error)
                if names or not error:
                    data["names"] = names
                db.execute(table.update().where(match).values(data=data))
    jobs.refresh_catalog = refresh

    @jobs.queue.task(name="farm.catalog.key_status", ignore_result=True)
    def key_status(ticket):
        # Only the worker receives credentials. Never persist their values.
        flags = {p: bool(os.getenv("FARM_" + p.upper() + "_API_KEY", "").strip())
                 for p in (*PROVIDERS, "openrouter")}
        with jobs.engine.begin() as db:
            match = table.c.provider == "_key_status"
            row = db.scalar(s.select(table.c.data).where(match).with_for_update())
            if row and row.get("ticket") == ticket:
                db.execute(table.update().where(match).values(data={"flags": flags}))
    jobs.key_status = key_status


def mount(app, authorize):
    import time
    import uuid
    import jobs
    from fastapi import Depends, HTTPException
    from sqlalchemy.exc import IntegrityError

    table, s = jobs.catalogs, jobs.s

    @app.post("/catalog/library", dependencies=[Depends(authorize)])
    def browse(family: str = ""):
        try:
            return {"names": library(family)}
        except (ValueError, httpx.HTTPError):
            raise HTTPException(503, "Cannot load Ollama library. Enter a model tag manually.")

    @app.post("/catalog/key-status", dependencies=[Depends(authorize)])
    def status(check: bool = False):
        match = table.c.provider == "_key_status"
        ticket = None
        try:
            with jobs.engine.begin() as db:
                row = db.scalar(s.select(table.c.data).where(match).with_for_update())
                if check and (not row or not row.get("ticket") or time.time()-row["started"] > 60):
                    ticket = uuid.uuid4().hex
                    data = {"ticket": ticket, "started": time.time()}
                    if row is None:
                        db.execute(table.insert().values(provider="_key_status", data=data))
                    else:
                        db.execute(table.update().where(match).values(data=data))
                    row = data
        except IntegrityError:
            raise HTTPException(409, "Check already started. Retry shortly.")
        if ticket:
            try:
                jobs.key_status.delay(ticket)
            except Exception:
                with jobs.engine.begin() as db:
                    current = db.scalar(s.select(table.c.data).where(match).with_for_update())
                    if current and current.get("ticket") == ticket:
                        db.execute(table.delete().where(match))
                raise HTTPException(503, "Worker queue unavailable.")
        return {"pending": bool(row and row.get("ticket")), "flags": (row or {}).get("flags")}

    @app.get("/catalog/active")
    def active():
        return {"models": ext.models(), "locked": ext.enforced()}

    @app.post("/catalog/{provider}/{action}", dependencies=[Depends(authorize)])
    def manage(provider: str, action: str, name: str = ""):
        if provider not in PROVIDERS or action not in ("list", "refresh", "enable", "disable"):
            raise HTTPException(404, "Unknown catalog action")
        if ext.enforced() and action in ("enable", "refresh"):
            raise HTTPException(403, "Zero Budget is enforced")
        match = table.c.provider == provider
        prefix = PROVIDERS[provider]
        pinned = [m[len(prefix):] for m in ext.environment_models() if m.startswith(prefix)]
        now = time.time()
        ticket = ""
        try:
            with jobs.engine.begin() as db:
                row = db.scalar(s.select(table.c.data).where(match).with_for_update())
                data = row or {"names": [], "enabled": []}
                pending = bool(data.get("ticket"))
                if pending and now - data["started"] > 300:
                    data.update(ticket="", error="Refresh timed out. Check worker availability.")
                    pending = False
                if action == "refresh" and not pending:
                    ticket = uuid.uuid4().hex
                    data.update(ticket=ticket, started=now, error="")
                if action in ("enable", "disable"):
                    if name in pinned:
                        raise HTTPException(409, "Manage this ID in .env")
                    if action == "enable" and not ext.text_model(prefix + name):
                        raise HTTPException(422, "Choose a text-generation model, not an audio or image generator")
                    if action == "enable" and (name not in data["names"] or not ext.valid_id(name)):
                        raise HTTPException(422, "Refresh the provider catalog first")
                    selected = set(data["enabled"])
                    (selected.add if action == "enable" else selected.discard)(name)
                    data["enabled"] = sorted(selected)
                if action != "list" and not (action == "refresh" and pending):
                    if row is None:
                        db.execute(table.insert().values(provider=provider, data=data))
                    else:
                        db.execute(table.update().where(match).values(data=data))
        except IntegrityError:
            raise HTTPException(409, "Catalog changed. Refresh and retry.")
        if ticket:
            try:
                jobs.refresh_catalog.delay(provider, ticket)
            except Exception:
                with jobs.engine.begin() as db:
                    current = db.scalar(s.select(table.c.data).where(match).with_for_update())
                    if current and current.get("ticket") == ticket:
                        current.update(ticket="", error="Worker queue unavailable.")
                        db.execute(table.update().where(match).values(data=current))
                raise HTTPException(503, "Worker queue unavailable.")
        return dict(names=[n for n in data["names"] if ext.text_model(prefix+n)], enabled=data["enabled"], pinned=pinned,
                    pending=bool(data.get("ticket")), error=data.get("error", ""),
                    locked=ext.enforced())
