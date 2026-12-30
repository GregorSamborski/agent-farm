"""Local model inventory. Only mutations require the operator key."""

import os, secrets, threading, re, json
import httpx
from fastapi import Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

base = "http://ollama:11434/api/"
lock = threading.Lock()
state = {"busy": False, "status": "Idle"}


class Operation(BaseModel):
    name: str


def inventory():
    try:
        tags = httpx.get(base + "tags", timeout=6)
        tags.raise_for_status()
        ps = httpx.get(base + "ps", timeout=6)
        ps.raise_for_status()
        loaded = {m["name"]: m for m in ps.json()["models"]}
        return [
            dict(
                name=x["name"],
                bytes=x.get("size"),
                quant=x.get("details", {}).get("quantization_level"),
                vram=loaded.get(x["name"], {}).get("size_vram"),
            )
            for x in tags.json()["models"]
            if not x.get("remote_host") and "cloud" not in x["name"].lower()
        ]
    except Exception:
        raise HTTPException(503, "Cannot read Ollama inventory")


def run(action, name):
    try:
        if action == "pull":
            with httpx.stream(
                "POST", base + "pull", json={"model": name, "stream": True}, timeout=300
            ) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise ValueError()
                    suffix = (
                        f" {100*data['completed']/data['total']:.1f}%"
                        if data.get("total") and data.get("completed")
                        else ""
                    )
                    state["status"] = (
                        name + " · " + data.get("status", "Downloading") + suffix
                    )
        else:
            if action == "delete":
                resp = httpx.request(
                    "DELETE", base + "delete", json={"model": name}, timeout=90
                )
            else:
                resp = httpx.post(
                    base + "generate",
                    json={"model": name, "keep_alive": 0, "stream": False},
                    timeout=90,
                )
            resp.raise_for_status()
        state["status"] = action + " · " + name + " · done"
    except Exception as exc:
        state["status"] = (
            action
            + " · "
            + name
            + " · "
            + type(exc).__name__
            + (
                " " + str(exc.response.status_code)
                if isinstance(exc, httpx.HTTPStatusError)
                else ""
            )
        )
    finally:
        state["busy"] = False
        lock.release()


def authorize(x_farm_key: str = Header(default="")):
    secret = os.getenv("FARM_MODEL_KEY", "")
    if not secret or not secrets.compare_digest(
        x_farm_key.encode(), secret.encode()
    ):
        raise HTTPException(403, "Check the model management key.")


def mount(app):
    import model_catalog
    model_catalog.mount(app, authorize)

    @app.get("/models-panel", response_class=HTMLResponse)
    def panel():
        return PAGE

    @app.get("/inventory")
    def info():
        return dict(models=inventory(), **state)

    @app.post("/inventory/{action}", status_code=202)
    def change(action: str, body: Operation, x_farm_key: str = Header(default="")):
        authorize(x_farm_key)
        name = body.name.strip()
        if (
            action not in ("pull", "unload", "delete")
            or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9_.-]+)?", name
            )
            or len(name) > 140
            or "cloud" in name.lower()
        ):
            raise HTTPException(422, "Use a local model name such as qwen3:8b.")
        if action != "pull" and name not in {x["name"] for x in inventory()}:
            raise HTTPException(404, "Unknown local model")
        if not lock.acquire(False):
            raise HTTPException(409, "Another operation is running.")
        state.update(busy=True, status=action + " · " + name)
        threading.Thread(target=run, args=(action, name), daemon=True).start()
        return dict(state)


from cockpit_ui import standalone

PAGE = standalone("models")
