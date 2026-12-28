"""Bounded local workspace memory. No code execution or extra model calls."""
import ast,re,html
from pathlib import Path
import recovery

HEADER="# Agent Farm project memory v1\n"
NAMES=("PROJECT.md","FARM_PROJECT.md")
HISTORY="## Accepted changes\n"

def document(root):
    for name in NAMES:
        p=root/name
        if p.is_file() and not p.is_symlink() and p.read_bytes().startswith(HEADER.encode()):
            return p
    return next((root/n for n in NAMES if not (root/n).exists() and not (root/n).is_symlink()),None)

def read(root):
    p=document(root)
    if not p or not p.exists():return ""
    return recovery.clean(p.read_text(errors="replace"))[:7500]

def short(text,n=220):
    return html.escape(" ".join(recovery.clean(text).split())[:n],quote=False)

def imports(path,text):
    if path.endswith(".py"):
        try:
            for node in ast.walk(ast.parse(text)):
                if isinstance(node,ast.Import):
                    for alias in node.names:yield alias.name
                if isinstance(node,ast.ImportFrom):yield "."*node.level+(node.module or "")
        except (ValueError,SyntaxError,RecursionError):return
    elif path.endswith((".html",".htm")):
        yield from re.findall(r"""<(?:script|link)\b[^>]{0,400}?\b(?:src|href)\s*=\s*["']([^"'?#]+)""",text,re.I)
    else:
        yield from re.findall(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)["']([^"'?#]+)""",text)

def update(root,state,t,outputs,entry,reason):
    import workspace_build as w
    p=document(root)
    if not p:return None
    info=w.ws.tree(root)
    if not p.exists() and len(info["entries"])>=w.ws.COUNT-1:return None
    paths=[x["path"] for x in info["entries"] if not x["directory"] and w.allowed(x["path"])
           and x["path"].endswith((".js",".jsx",".ts",".tsx",".mjs",".py",".html",".htm",".css"))]
    paths.sort(key=lambda x:(x!=entry,x not in outputs,x))
    lines=[]
    for path in paths[:40]:
        with w.ws.target(root,path).open("rb") as f:text=f.read(48000).decode(errors="replace")
        deps=list(dict.fromkeys(x for x in imports(path,text) if ":" not in x))[:8]
        lines.append("- "+short(path,120)+(" -> "+short(", ".join(deps)) if deps else ""))
    old=read(root).partition(HISTORY)[2].splitlines()
    note="- "+short(t["task"])+" | "+short(", ".join(outputs))
    if reason:note+=" | Decision: "+short(reason)
    advice=t.get("recovery") or {}
    if advice:note+=" | Issue: "+short(advice.get("cause",""))+" | Strategy: "+short(advice.get("strategy",""))
    elif t.get("restart_strategy"):note+=" | Restart: "+short(t["restart_strategy"])
    history=[note]+[x for x in old if x.startswith("- ")][:7]
    body=HEADER+"Entry: "+short(entry or "not detected")+"\n"+HISTORY+"\n".join(history)[:2400]+"\n\n## Source map (static import hints)\n"+"\n".join(lines)[:4500]+"\n"
    if sum(x.get("size",0) for x in info["entries"])+len(body.encode())>w.ws.TOTAL:return None
    p.write_text(body,encoding="utf-8")
    return p.name
