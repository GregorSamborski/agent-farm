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


def mount(app):
    @app.get("/models-panel", response_class=HTMLResponse)
    def panel():
        return PAGE

    @app.get("/inventory")
    def info():
        return dict(models=inventory(), **state)

    @app.post("/inventory/{action}", status_code=202)
    def change(action: str, body: Operation, x_farm_key: str = Header(default="")):
        secret = os.getenv("FARM_MODEL_KEY", "")
        if not secret or not secrets.compare_digest(
            x_farm_key.encode(), secret.encode()
        ):
            raise HTTPException(403, "Check the model management key.")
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


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Models</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#eaf1f3;background:#10171b;font:15px/1.5 system-ui}main{max-width:1220px;margin:auto;padding:20px 4%}
.row{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
article{background:#192329;border:1px solid #304047;border-radius:14px;padding:20px;margin-bottom:14px}h1{font-size:30px;letter-spacing:-1px;margin:6px 0 15px}
small,p{color:#abc0c8;font-size:14px}button,input{background:#10191e;border:1px solid #405057;font:inherit;color:inherit;padding:9px 13px;border-radius:8px;max-width:100%}button{cursor:pointer}button:hover{border-color:#86edbe}#pull{background:#86edbe;color:#0c2922;font-weight:650}button:disabled{opacity:.5;cursor:default}#error,.danger{color:#ffa092}.green{color:#86edbe}strong{overflow-wrap:anywhere}
</style><main><div class="row"><h1>Models</h1><button id="refresh">Refresh</button></div>
<article><div class="row"><input id="key" type="password" placeholder="Management key" autocomplete="off" aria-label="Management key"><input id="name" placeholder="Model tag, e.g. qwen3:8b" aria-label="Model tag"><button id="pull">Pull model</button></div>
<p>Key required for changes. Use only on a trusted network. Avoid model changes while tasks are running.</p><div id="state" class="green"></div><div id="error" role="alert"></div></article><div id="list"></div></main>
<script>
const $=id=>document.getElementById(id);
function add(p,tag,v,cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=v;p.append(e);return e}
async function request(path,data){const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json','X-Farm-Key':$('key').value.trim()},body:JSON.stringify(data)}:{cache:'no-store'});let d=await r.json();if(!r.ok)throw Error(d.detail);return d}
async function change(action,name){
 if(action==='delete'&&prompt('Delete from disk? Type the exact model name to confirm. Existing agents may depend on it.')!==name)return;
 try{$('error').textContent='';await request('/inventory/'+action,{name});await refresh()}catch(e){$('error').textContent=e.message}
}
async function refresh(){
 try{const d=await request('/inventory');$('list').replaceChildren();$('state').textContent=d.status;$('pull').disabled=d.busy;
 for(const x of d.models){
 const a=add($('list'),'article','','row'),box=add(a,'div','');add(box,'strong',x.name);add(box,'div', (x.bytes/1e9).toFixed(2)+' GB · '+(x.quant||'unknown')+' · '+(x.vram==null?'Not loaded':(x.vram/2**30).toFixed(2)+' GiB in VRAM'),x.vram==null?'':'green');
 const tools=add(a,'div','','row');for(const action of ['unload','delete']){const b=add(tools,'button',action==='delete'?'Delete':'Unload',action==='delete'?'danger':'');b.disabled=d.busy||(action==='unload'&&x.vram==null);b.onclick=()=>change(action,x.name)}
 }}catch(e){$('error').textContent=e.message}
}
$('pull').onclick=()=>change('pull',$('name').value);$('refresh').onclick=refresh;refresh();setInterval(()=>{if(!document.hidden)refresh()},5000)
</script></html>"""
