"""Opt-in Chat Completions transport for explicitly selected build roles."""
import os
import re
from urllib.parse import urlsplit

import httpx

PREFIX = "external:"
GEMINI = "gemini-api::"
GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT = "https://api.openai.com/v1"


FREEAI = "free-ai::"
ROUTER = "openrouter::"
FREE = ROUTER + "openrouter/free"


def enforced():
    return os.getenv("FARM_ZERO_BUDGET", "").strip().lower() not in ("", "off", "false", "0", "no")


def models(zero=False):
    free = [FREE] if os.getenv("FARM_OPENROUTER_FREE", "").lower() in ("1", "true", "yes", "on") else []
    if zero or enforced():
        return free
    return (free + _configured(PREFIX, "FARM_EXTERNAL_MODELS")
            + _configured(GEMINI, "FARM_GEMINI_MODELS")
            + _configured(FREEAI, "FARM_FREEAI_MODELS"))


def _configured(prefix, setting):
    names = (s.strip() for s in os.getenv(setting, "").split(","))
    return list(dict.fromkeys(prefix + s for s in names
                if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,150}", s)
                and not s.endswith((":cloud", "-cloud"))))


def external(model):
    return bool(model and model.startswith((PREFIX, GEMINI, FREEAI, ROUTER)))


def chat(args, timeout, zero=False):
    model = args["model"]
    if (zero or enforced()) and model != FREE:
        raise RuntimeError("Zero Budget blocks this external model")
    if model not in models(zero):
        raise RuntimeError("External model is disabled or no longer configured")
    if model == FREE:
        prefix, setting, base = ROUTER, "FARM_OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"
    elif model.startswith(FREEAI):
        prefix, setting, base = FREEAI, "FARM_FREEAI_API_KEY", "https://api.free.ai/v1"
    elif model.startswith(GEMINI):
        prefix, setting, base = GEMINI, "FARM_GEMINI_API_KEY", GOOGLE
    else:
        prefix, setting = PREFIX, "FARM_EXTERNAL_API_KEY"
        base = (os.getenv("FARM_EXTERNAL_BASE_URL") or DEFAULT).rstrip("/")
    key = os.getenv(setting, "").strip()
    if not key:
        raise RuntimeError(f"Missing {setting} on worker")
    try:
        url = urlsplit(base)
        valid = (url.scheme == "https" and url.hostname and url.username is None
                 and not url.query and not url.fragment and "\\" not in base
                 and not any(c.isspace() for c in base))
    except ValueError:
        valid = False
    if not valid:
        raise RuntimeError("Expected an HTTPS base URL without credentials, query or fragment")
    messages = [dict(m) for m in args["messages"]]
    for message in messages:
        images = message.pop("images", [])
        if images:
            parts = [{"type": "text", "text": message["content"]}]
            for image in images:
                mime = "jpeg" if image.startswith("/9j/") else "png"
                parts.append({"type": "image_url", "image_url": {
                    "url": f"data:image/{mime};base64,{image}"}})
            message["content"] = parts
    body = dict(model=model[len(prefix):], messages=messages)
    body["max_tokens" if prefix != PREFIX else "max_completion_tokens"] = args["options"]["num_predict"]
    if model == FREE:
        body["provider"] = {"require_parameters": True,
                            "max_price": {"prompt": 0, "completion": 0, "request": 0}}
    if isinstance(args.get("format"), dict):
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "farm_reply", "schema": args["format"]}}
    # Never propagate provider error bodies or an authenticated request to task logs.
    try:
        response = httpx.post(base + "/chat/completions", json=body,
                              headers={"Authorization": "Bearer " + key},
                              timeout=timeout, trust_env=False, follow_redirects=False)
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        raise RuntimeError("External model connection failed") from None
    if not response.is_success:
        raise RuntimeError(f"External model HTTP {response.status_code}")
    try:
        data = response.json()
        choice = data["choices"][0]
        limited = choice.get("finish_reason") == "length"
        content = choice["message"].get("content")
        if not limited and (not isinstance(content, str) or not content.strip()):
            raise ValueError
        usage = data.get("usage") or {}
        result = dict(message={"content": "" if limited else content},
                      done_reason="length" if limited else "stop",
                      prompt_eval_count=usage.get("prompt_tokens", 0),
                      eval_count=usage.get("completion_tokens", 0))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        raise RuntimeError("Invalid or empty external model reply") from None
    return httpx.Response(200, json=result, request=httpx.Request("POST", "https://external.invalid"))
