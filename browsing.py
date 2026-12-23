import os, time, json, base64, tempfile
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
from renderer import send


def blocked(raw):
    text = raw[:65536].lower()
    return any(
        s in text
        for s in (
            b"/cdn-cgi/challenge-platform/",
            b"cf-chl-",
            b"<title>just a moment",
            b"<title>attention required! | cloudflare",
        )
    )


def render(url, raw):
    import public_sources as ps

    root = Path(os.getenv("RENDER_DIR", "/exchange"))
    heartbeat = root / "heartbeat.json"
    if not heartbeat.exists() or time.time() - heartbeat.stat().st_mtime > 45:
        raise ValueError("Browser service offline")
    origin = urlsplit(url)
    deadline = time.monotonic() + 34
    with tempfile.TemporaryDirectory(dir=root) as folder:
        job = Path(folder)
        html = raw.decode("utf-8", "replace")
        send(job / "input.json", dict(url=url, html=html))
        size = 0
        n = 1
        output = job / "output.json"
        while time.monotonic() < deadline:
            if output.exists():
                result = json.loads(output.read_text())
                text = result.get("text", "")
                if (
                    not text
                    or blocked(text.encode())
                    or text.lower().startswith(
                        ("just a moment", "verify you are human")
                    )
                ):
                    raise ValueError(
                        result.get("error", "Browser returned no readable content")
                    )
                return text
            path = job / f"{n}.ask"
            if n <= 16 and path.exists():
                answer = {}
                try:
                    query = json.loads(path.read_text())
                    target = query["url"]
                    u, _ = ps.parse_url(target)
                    if (u.scheme, u.netloc) == (
                        origin.scheme,
                        origin.netloc,
                    ) and size < 6000000:
                        _, body = ps.fetch(
                            target, min(deadline, time.monotonic() + 6), origin=origin
                        )
                        size += len(body)
                        if size <= 6000000:
                            answer = dict(
                                data=base64.b64encode(body).decode(),
                                type=(
                                    "application/javascript"
                                    if query["kind"] == "script"
                                    else "application/json"
                                ),
                            )
                except Exception:
                    pass
                send(job / f"{n}.reply", answer)
                n += 1
            else:
                time.sleep(0.04)
    raise ValueError("Browser timeout")


def extract_page(url, raw, mode, article=False):
    import public_sources as ps

    if blocked(raw):
        raise ValueError("Cloudflare challenge detected")
    doc = BeautifulSoup(raw, "html.parser")
    for el in doc.select(
        "#comments,.comments,.related-posts,.share-buttons,.advertisement"
    ):
        el.decompose()
    root = (
        (
            doc.select_one('[itemprop="articleBody"],.entry-content')
            or doc.find("article")
            or doc.find("main")
            or doc
        )
        if article
        else doc
    )
    text = ps.clean(str(root))
    label = "Article" if article else "HTML"
    warning = ""
    if mode == "browser" or (
        mode == "auto"
        and doc.find("script")
        and (len(text) < 180 or "enable javascript" in text.lower()[:500])
    ):
        try:
            rendered = render(url, raw)
            if len(rendered) >= 180 or not article:
                return "Browser", rendered, ""
            warning = "Browser returned a short excerpt"
        except Exception as exc:
            warning = (
                str(exc)[:100] if isinstance(exc, ValueError) else type(exc).__name__
            )
    if (
        (article and len(text) < 180)
        or not text
        or "enable javascript" in text.lower()[:150]
    ):
        raise ValueError(warning or "No readable content")
    return label, text, warning
