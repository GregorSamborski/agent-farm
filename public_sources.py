"""Small bounded reader for public HTTP(S), RSS and Atom."""

import hashlib
import ipaddress
import re
import socket
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

import urllib3
from bs4 import BeautifulSoup
from defusedxml.ElementTree import fromstring


def parse_url(url):
    if len(url) > 1600 or any(ord(x) < 33 or x in "\\" for x in url):
        raise ValueError("Invalid URL")
    u = urlsplit(url)
    if (
        u.scheme not in ("http", "https")
        or not u.hostname
        or u.username is not None
        or u.port not in (None, 443 if u.scheme == "https" else 80)
    ):
        raise ValueError("Use public HTTP or HTTPS URLs on standard ports")
    name = u.hostname.encode("idna").decode("ascii")
    if (
        not re.fullmatch(r"[A-Za-z0-9.-]+", name)
        or "." not in name
        or name.endswith((".local", ".internal", ".localhost"))
    ):
        raise ValueError("Use a public hostname")
    return u, name


def fetch(url, deadline, origin=None):
    for _ in range(4):
        u, host = parse_url(url)
        if origin and (origin.scheme, origin.netloc) != (u.scheme, u.netloc):
            raise ValueError("Cross-origin resource")
        secure = u.scheme == "https"
        port = 443 if secure else 80
        addresses = [
            a[4][0]
            for a in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        ]
        for addr in addresses:
            ip = ipaddress.ip_address(addr)
            if not ip.is_global or ip.is_multicast or ip.is_reserved:
                raise ValueError("Blocked non-public destination")
        if not addresses or time.monotonic() > deadline:
            raise TimeoutError()
        # Connect only to the validated numeric address, including after redirects.
        pool = (
            urllib3.HTTPSConnectionPool(
                addresses[0],
                port,
                server_hostname=host,
                assert_hostname=host,
                cert_reqs="CERT_REQUIRED",
            )
            if secure
            else urllib3.HTTPConnectionPool(addresses[0], port)
        )
        with pool:
            resp = pool.urlopen(
                "GET",
                urlunsplit(("", "", u.path or "/", u.query, "")),
                headers={
                    "Host": host,
                    "User-Agent": "AgentFarm/0.5 RSS reader",
                    "Accept-Encoding": "identity",
                },
                redirect=False,
                retries=False,
                preload_content=False,
                timeout=urllib3.Timeout(connect=4, read=6),
            )
            try:
                if resp.headers.get("cf-mitigated", "").lower() == "challenge":
                    raise ValueError(f"Cloudflare challenge (HTTP {resp.status})")
                if resp.status in (301, 302, 303, 307, 308) and resp.headers.get(
                    "Location"
                ):
                    url = urljoin(url, resp.headers["Location"])
                    continue
                if resp.status != 200:
                    suffix = (
                        " via Cloudflare"
                        if resp.headers.get("cf-ray")
                        or "cloudflare" in resp.headers.get("Server", "").lower()
                        else ""
                    )
                    raise ValueError(f"HTTP {resp.status}" + suffix)
                if (
                    resp.headers.get("Content-Encoding", "identity").lower()
                    != "identity"
                ):
                    raise ValueError("Unexpected compression")
                data = bytearray()
                while True:
                    if time.monotonic() > deadline:
                        raise TimeoutError()
                    chunk = resp.read1(32768, decode_content=False)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > 2000000:
                        raise ValueError("Source exceeds 2 MB")
                return url, bytes(data)
            finally:
                resp.close()
    raise ValueError("Too many redirects")


def clean(raw):
    doc = BeautifulSoup(raw, "html.parser")
    for el in doc.select(
        "script,style,svg,noscript,header,footer,nav,form,aside,template"
    ):
        el.decompose()
    return " ".join((doc.find("main") or doc.body or doc).stripped_strings)


def is_feed(data):
    return re.search(rb"<(?:rss|feed|rdf:RDF|atom:feed)(?:\s|>)", data[:8192], re.I)


def extract(url, data):
    if is_feed(data):
        root = fromstring(data, forbid_dtd=True)
        for node in root.iter():
            if node.tag.split("}")[-1] not in ("item", "entry"):
                continue
            fields = {}
            for el in node:
                name = el.tag.split("}")[-1]
                if name == "link" and el.get("rel", "alternate") != "alternate":
                    continue
                fields[name] = el.get("href") or "".join(el.itertext()).strip()
            link = urljoin(url, fields.get("link", ""))
            try:
                parse_url(link)
            except ValueError:
                link = url
            title = fields.get("title", "")[:250]
            body = clean(
                fields.get("description")
                or fields.get("summary")
                or fields.get("content")
                or fields.get("encoded", "")
            )
            if title or body:
                yield title, link, body
    else:
        text = clean(data)
        if text:
            yield urlsplit(url).hostname, url, text


def collect(sources, seen, mode="auto"):
    import browsing

    items = []
    errors = []
    known = set(seen)
    checked = 0
    for source in sources:
        try:
            url, data = fetch(source, time.monotonic() + 15)
            entries = []
            if browsing.blocked(data):
                raise ValueError("Cloudflare challenge detected")
            method, warning = "RSS", ""
            if not is_feed(data):
                method, body, warning = browsing.extract_page(url, data, mode)
                entries.append((urlsplit(url).hostname, url, body))
            for entry in (extract(url, data) if is_feed(data) else []):
                entries.append(entry)
                if len(entries) == 5:
                    break
            if not entries:
                raise ValueError("No readable items")
            for title, link, text in entries:
                checked += 1
                fingerprint = hashlib.sha256(
                    repr((link, title, text)).encode()
                ).hexdigest()
                if "04:" + fingerprint in known:
                    continue
                known.add("04:" + fingerprint)
                items.append(
                    dict(
                        title=title,
                        method=method,
                        warning=warning,
                        url=link,
                        text=text,
                        feed=url if is_feed(data) else None,
                        fingerprint="04:" + fingerprint,
                    )
                )
        except Exception as exc:
            errors.append(
                dict(
                    source=source,
                    error=(
                        str(exc)[:120]
                        if isinstance(exc, ValueError)
                        else type(exc).__name__
                    ),
                )
            )
    return items, errors, checked
