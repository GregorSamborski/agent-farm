"""Opt-in model transport for explicitly selected build roles."""
import json
import os
import re
from urllib.parse import urlsplit

import httpx

PREFIX = "external:"
CLAUDE = "claude-api::"
GEMINI = "gemini-api::"
GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT = "https://api.openai.com/v1"


FREEAI = "free-ai::"
ROUTER = "openrouter::"
FREE = ROUTER + "openrouter/free"


def enforced():
    return os.getenv("FARM_ZERO_BUDGET", "").strip().lower() not in ("", "off", "false", "0", "no")


def saved_models():
    return []


def models(zero=False):
    configured = environment_models(zero)
    if zero or enforced():
        return configured
    return list(dict.fromkeys(m for m in configured + saved_models() if text_model(m)))


def environment_models(zero=False):
    free = [FREE] if os.getenv("FARM_OPENROUTER_FREE", "").lower() in ("1", "true", "yes", "on") else []
    if zero or enforced():
        return free
    return (free + _configured(PREFIX, "FARM_EXTERNAL_MODELS")
            + _configured(CLAUDE, "FARM_CLAUDE_MODELS")
            + _configured(GEMINI, "FARM_GEMINI_MODELS")
            + _configured(FREEAI, "FARM_FREEAI_MODELS"))


def valid_id(name):
    return (isinstance(name, str) and len(name) <= 148
            and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]*", name))
            and not name.endswith((":cloud", "-cloud")))


def text_model(model):
    """Exclude known Gemini non-text output families from the chat workflow.

    generateContent alone also advertises speech and image generation.
    Unknown/custom provider IDs stay eligible; do not infer their capabilities.
    """
    if not model or not model.startswith(GEMINI):
        return True
    name=model[len(GEMINI):].lower()
    return not (re.search(r"(?:^|[-_.])(?:tts|embedding|native-audio)(?:$|[-_.])",name)
                or name.startswith(("imagen-", "veo-", "lyria-")))


def _configured(prefix, setting):
    names = (s.strip() for s in os.getenv(setting, "").split(","))
    return list(dict.fromkeys(prefix + s for s in names
                if valid_id(s) and text_model(prefix + s)))


def external(model):
    return bool(model and model.startswith((PREFIX, GEMINI, FREEAI, ROUTER, CLAUDE)))


def connection(model):
    if model == FREE:
        prefix, setting, base = ROUTER, "FARM_OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"
    elif model.startswith(CLAUDE):
        prefix, setting, base = CLAUDE, "FARM_CLAUDE_API_KEY", "https://api.anthropic.com/v1"
    elif model.startswith(FREEAI):
        prefix, setting, base = FREEAI, "FARM_FREEAI_API_KEY", "https://api.free.ai/v1"
    elif model.startswith(GEMINI):
        prefix, setting, base = GEMINI, "FARM_GEMINI_API_KEY", GOOGLE
    else:
        prefix, setting = PREFIX, "FARM_EXTERNAL_API_KEY"
        base = (os.getenv("FARM_EXTERNAL_BASE_URL") or DEFAULT).rstrip("/")
    try:
        url = urlsplit(base)
        valid = (url.scheme == "https" and url.hostname and url.username is None
                 and not url.query and not url.fragment and "\\" not in base
                 and not any(c.isspace() for c in base))
    except ValueError:
        valid = False
    if not valid:
        raise RuntimeError("Expected an HTTPS base URL without credentials, query or fragment")
    return prefix, setting, base


class ProviderFailure(RuntimeError):
    """Only sanitised categories and status codes cross the transport boundary."""
    def __init__(self, model, reason, status=None, retry_after=None, retry=False):
        super().__init__("External model "+reason)
        self.model = model
        self.status = status
        self.reason = reason
        self.retry = retry and not retry_after
        self.delay = retry_seconds(retry_after) if retry_after else (
            300 if status in (401,403,404,429) else 60)


class RateLimited(ProviderFailure):
    def __init__(self, model, retry_after=None):
        super().__init__(model,"HTTP 429",429,retry_after)


def retry_seconds(value):
    from datetime import datetime, timezone
    from email.utils import parsedate_to_datetime
    import math
    raw = str(value or "").strip()
    try:
        if raw.isascii() and raw.isdigit():
            return max(1, int(raw[:12]))
        seconds = (parsedate_to_datetime(raw)-datetime.now(timezone.utc)).total_seconds()
        return max(1, math.ceil(seconds))
    except (ValueError, TypeError, OverflowError, IndexError):
        return 300


def chat(args, timeout, zero=False):
    model = args["model"]
    if (zero or enforced()) and model != FREE:
        raise RuntimeError("Zero Budget blocks this external model")
    if not text_model(model):
        raise ProviderFailure(model,"not a text-generation model",status=400)
    if model not in models(zero):
        raise RuntimeError("External model is disabled or no longer configured")
    prefix, setting, base = connection(model)
    key = os.getenv(setting, "").strip()
    if not key:
        raise RuntimeError(f"Missing {setting} on worker")
    messages = [dict(m) for m in args["messages"]]
    for message in messages:
        images = message.pop("images", [])
        if images:
            parts = [{"type": "text", "text": message["content"]}]
            for image in images:
                mime = "jpeg" if image.startswith("/9j/") else "png"
                if prefix == CLAUDE:
                    parts.append({"type": "image", "source": {"type": "base64",
                                  "media_type": "image/" + mime, "data": image}})
                    continue
                parts.append({"type": "image_url", "image_url": {
                    "url": f"data:image/{mime};base64,{image}"}})
            message["content"] = parts
    body = dict(model=model[len(prefix):], messages=messages)
    body["max_tokens" if prefix != PREFIX else "max_completion_tokens"] = args["options"]["num_predict"]
    if model == FREE:
        body["provider"] = {"require_parameters": True,
                            "max_price": {"prompt": 0, "completion": 0, "request": 0}}
    headers = {"Authorization": "Bearer " + key}
    endpoint = base + "/chat/completions"
    structured = isinstance(args.get("format"), dict)
    if prefix == CLAUDE:
        endpoint = base + "/messages"
        headers["anthropic-version"] = "2026-10-21"
        system = [m["content"] for m in messages if m["role"] == "system"]
        if system:
            body["system"] = "\n\n".join(system)
        body["messages"] = [m for m in messages if m["role"] != "system"]
        if structured:
            # Capture one schema-shaped reply. No tool is executed.
            body["tools"] = [{"name": "farm_reply", "description": "Submit the final answer.",
                              "input_schema": args["format"]}]
            body["tool_choice"] = {"type": "tool", "name": "farm_reply",
                                   "disable_parallel_tool_use": True}
    elif structured and prefix==GEMINI and args.get("_json_retry"):
        body["response_format"]={"type":"json_object"}
    elif structured:
        body["response_format"] = {"type": "json_schema", "json_schema": {
            "name": "farm_reply", "schema": args["format"]}}
    # Never propagate provider error bodies or an authenticated request to task logs.
    try:
        response = httpx.post(endpoint, json=body, headers=headers,
                              timeout=timeout, trust_env=False, follow_redirects=False)
    except (httpx.ConnectError,httpx.ConnectTimeout,httpx.PoolTimeout):
        raise ProviderFailure(model,"connection failed",retry=True) from None
    except httpx.TimeoutException:
        raise ProviderFailure(model,"timeout") from None
    except (httpx.HTTPError,httpx.InvalidURL,ValueError,OSError):
        raise ProviderFailure(model,"connection failed") from None
    status = response.status_code
    if status != 200:
        after = getattr(response,"headers",{}).get("Retry-After")
        if status == 429:
            raise RateLimited(model,after)
        category={401:"authentication",403:"access denied",404:"model or endpoint missing",
                  408:"timeout",413:"request size",500:"server",502:"gateway",503:"unavailable",504:"timeout"}.get(status,"request")
        if status==400:
            # Only emit fixed labels. Never put response text, keys or prompts in logs.
            try:detail=str(response.json().get("error",""))[:8000].lower()
            except (ValueError,AttributeError):detail=""
            category=next((label for label,terms in (
                ("schema",("schema","response_format","responseformat","response_schema")),
                ("context",("context length","input token","too many tokens")),
                ("token setting",("max_tokens","max_output_tokens")),
                ("credentials",("api key","api_key"))) if any(x in detail for x in terms)),"invalid request")
        raise ProviderFailure(model,f"HTTP {status} ({category})",status,after,
                              retry=status in (408,500,502,503,504))
    try:
        data = response.json()
        if not isinstance(data,dict) or data.get("error") is not None:
            raise ValueError
        if prefix == CLAUDE:
            if data.get("stop_reason") in ("refusal","safety"):
                raise RuntimeError("External model refused the request")
            if data.get("stop_reason") not in ("end_turn","tool_use","stop_sequence","max_tokens"):
                raise ValueError
            limited = data.get("stop_reason") == "max_tokens"
            content = ""
            if not limited:
                content = _claude_content(data, structured)
        else:
            choice = data["choices"][0]
            reason = choice.get("finish_reason")
            if reason in ("content_filter","safety","refusal") or (choice.get("message") or {}).get("refusal"):
                raise RuntimeError("External model refused the request")
            if choice.get("error") is not None or reason not in ("stop","length","tool_calls"):
                raise ValueError
            limited = reason == "length"
            content = choice["message"].get("content")
        calls=choice["message"].get("tool_calls") if prefix!=CLAUDE and not limited else None
        if not calls and not limited and (not isinstance(content, str) or not content.strip()):
            raise ValueError
        if prefix!=CLAUDE and reason=="tool_calls" and not calls:
            raise ValueError
        if calls and (not isinstance(calls,list) or not all(isinstance(c,dict) and
                isinstance(c.get("function"),dict) and c["function"].get("name") for c in calls)):
            raise ValueError
        if structured and not limited and not calls:
            parsed=json.loads(content)
            if args["format"].get("type")=="object" and not isinstance(parsed,dict):
                raise ValueError
        usage = data.get("usage") or {}
        for key in ("input_tokens","output_tokens","prompt_tokens","completion_tokens"):
            if key in usage and (type(usage[key]) is not int or usage[key]<0):
                raise ValueError
        result = dict(message={"content": "" if limited else content},
                      done_reason="length" if limited else "stop",
                      prompt_eval_count=usage.get("input_tokens" if prefix == CLAUDE else "prompt_tokens", 0),
                      eval_count=usage.get("output_tokens" if prefix == CLAUDE else "completion_tokens", 0))
        if calls:result["message"]["tool_calls"]=calls
        return httpx.Response(200, json=result, request=httpx.Request("POST", "https://external.invalid"))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, RecursionError, OverflowError):
        raise ProviderFailure(model,"invalid or empty reply",200) from None


def _claude_content(data, structured):
    if data.get("stop_reason") == "refusal":
        raise ValueError
    if not structured:
        return "".join(b["text"] for b in data["content"] if b["type"] == "text")
    calls = [b for b in data["content"] if b["type"] == "tool_use"]
    if (len(calls) != 1 or calls[0]["name"] != "farm_reply"
            or not isinstance(calls[0]["input"], dict)):
        raise ValueError
    return json.dumps(calls[0]["input"], ensure_ascii=False)
