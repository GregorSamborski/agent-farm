"""Small CSS subset shared by planning and offline Chromium."""
import re

IDENT = r"[A-Za-z_][A-Za-z0-9_-]*"
ATTR = re.compile(r"""\[\s*(id|name|type|role|data-[a-zA-Z0-9_-]+|aria-label)\s*=\s*(["']?)([a-zA-Z0-9_-]+(?: [a-zA-Z0-9_-]+)*)\2\s*\]""")
PART = re.compile(rf"[.#]?{IDENT}(?:[.#]{IDENT})*")


def normalize(selector):
    if not isinstance(selector,str) or len(selector)>100:
        raise ValueError("Invalid selector length")
    s=selector.strip()
    if s.startswith("css="):
        s=s[4:].strip()
    if not s:
        raise ValueError("Empty selector")
    # Parse one token at a time. Never drop filters or turn child into descendant.
    result=[]
    while s:
        part=PART.match(s)
        chunk=part[0] if part else ""
        s=s[len(chunk):]
        while s.startswith("["):
            m=ATTR.match(s)
            if not m or (not m[2] and " " in m[3]):
                raise ValueError("Unsupported CSS attribute")
            chunk+=f'[{m[1]}="{m[3]}"]'
            s=s[m.end():]
        if not chunk:
            raise ValueError("Use simple CSS selectors")
        result.append(chunk)
        if s:
            sep=re.match(r"\s*>\s*|\s+",s)
            if not sep or sep.end()==len(s):
                raise ValueError("Unsupported CSS operator")
            result.append(" > " if ">" in sep[0] else " ")
            s=s[sep.end():]
    out="".join(result)
    if len(out)>100:
        raise ValueError("Selector too long")
    return out


def step(data):
    if not isinstance(data,dict) or data.get("action") in ("manual","key","wait"):
        return data
    sel = normalize(data.get("selector", ""))
    value = data.get("value")
    # Some planners put the visible button caption in the otherwise unused value.
    # Preserve exact matching and let the browser reject missing or duplicate labels.
    if (sel == "button" and data.get("action") in ("click", "hover")
            and not data.get("label") and isinstance(value, str) and value.strip()):
        return dict(data, selector=sel, label=value, value="")
    return dict(data, selector=sel)
