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


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Models</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#eaf1f3;background:#10171b;font:15px/1.5 system-ui}main{max-width:1220px;margin:auto;padding:20px 4%}
.row{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
article{background:#192329;border:1px solid #304047;border-radius:14px;padding:20px;margin-bottom:14px}h1{font-size:30px;letter-spacing:-1px;margin:6px 0 15px}
small,p{color:#abc0c8;font-size:14px}button,input,select{background:#10191e;border:1px solid #405057;font:inherit;color:inherit;padding:9px 13px;border-radius:8px;max-width:100%}button{cursor:pointer}button:hover{border-color:#86edbe}#pull{background:#86edbe;color:#0c2922;font-weight:650}button:disabled{opacity:.5;cursor:default}#error,.danger{color:#ffa092}.green{color:#86edbe}strong{overflow-wrap:anywhere}

#items{max-height:360px;overflow:auto;margin-top:12px}
.entry{border-top:1px solid #304047;padding:9px 0}
.entry strong{font-size:14px;flex:1;min-width:100px}
#active,#error{overflow-wrap:anywhere}#search{flex:1;min-width:120px}
#discover{border-color:#86edbe}h2{font-size:19px}
</style><main><div class="row"><h1>Models</h1><button id="refresh">Refresh</button></div>
<article><div class="row"><input id="key" type="password" placeholder="Management key" autocomplete="off" aria-label="Management key"><input id="name" placeholder="Model tag, e.g. qwen3:8b" aria-label="Model tag"><button id="pull">Pull model</button></div>
<p>Enter FARM_MODEL_KEY to browse catalogs or make changes. Keep API keys in .env. Use only on a trusted network. Avoid model changes while tasks are running.</p><div id="state" class="green"></div><div id="error" role="alert"></div></article><article>
<div class="row"><strong>Provider keys</strong><button id="checkKeys">Check keys</button></div>
<p id="keyNote" role="status">Enter your management key to check the worker. API keys stay in .env.</p>
<div id="keyList"></div></article><article>
<div class="row"><strong>Model catalog</strong>
<select id="provider" aria-label="Provider">
<option value="ollama">Ollama library</option><option value="claude">Anthropic Claude</option>
<option value="gemini">Google Gemini</option><option value="freeai">Free.ai</option>
<option value="external">OpenAI / custom endpoint</option><option value="router">OpenRouter Free</option>
</select>
<button id="discover">Load catalog</button></div>
<p id="guide"></p>
<div class="row"><input type="search" id="search" placeholder="Search models" aria-label="Search models">
<button id="back" hidden>All families</button><small id="summary" role="status"></small></div>
<div id="items"></div>
</article>
<article><strong>External models in Developer</strong>
<p id="active"></p><small>External roles can send project data to providers and incur charges. Enabling a model makes it available to all build users. Verify schema support before long jobs.</small></article>
<h2>Installed in Ollama</h2>
<div id="list"></div></main>
<script>
const $=id=>document.getElementById(id);
function add(p,tag,v,cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=v;p.append(e);return e}
async function request(path,data){const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json','X-Farm-Key':$('key').value.trim()},body:JSON.stringify(data)}:{cache:'no-store'});let d=await r.json();if(!r.ok)throw Error(d.detail);return d}
async function change(action,name){
 if(action==='delete'&&prompt('Delete from disk? Type the exact model name to confirm. Existing agents may depend on it.')!==name)return;
 try{$('error').textContent='';await request('/inventory/'+action,{name});await refresh()}catch(e){$('error').textContent=e.message}
}
async function refresh(){
 try{const d=await request('/inventory');installed=new Set(d.models.map(m=>m.name));$('list').replaceChildren();$('state').textContent=d.status;$('pull').disabled=d.busy;
 for(const x of d.models){
 const a=add($('list'),'article','','row'),box=add(a,'div','');add(box,'strong',x.name);add(box,'div', (x.bytes/1e9).toFixed(2)+' GB · '+(x.quant||'unknown')+' · '+(x.vram==null?'Not loaded':(x.vram/2**30).toFixed(2)+' GiB in VRAM'),x.vram==null?'':'green');
 const tools=add(a,'div','','row');for(const action of ['unload','delete']){const b=add(tools,'button',action==='delete'?'Delete':'Unload',action==='delete'?'danger':'');b.disabled=d.busy||(action==='unload'&&x.vram==null);b.onclick=()=>change(action,x.name)}
 }}catch(e){$('error').textContent=e.message}
}
const guides={
 ollama:'Pick a family, then pull a tag. You can also enter a tag above.',
 claude:'Set FARM_CLAUDE_API_KEY in .env and recreate the worker.',
 gemini:'Set FARM_GEMINI_API_KEY in .env and recreate the worker.',
 freeai:'Set FARM_FREEAI_API_KEY in .env and recreate the worker. Requests use balance tokens.',
 external:'Set FARM_EXTERNAL_API_KEY and the matching FARM_EXTERNAL_BASE_URL in .env. Recreate the worker. Some listed IDs may not support chat.',
 router:'One automatic route. Set FARM_OPENROUTER_FREE=1 and FARM_OPENROUTER_API_KEY in .env and recreate API and worker.'
};
let records=[],family='',generation=0,poll,installed=new Set(),locked=false;
const providers={openrouter:['OpenRouter','openrouter::'],gemini:['Google Gemini','gemini-api::'],claude:['Anthropic Claude','claude-api::'],freeai:['Free.ai','free-ai::'],external:['OpenAI / custom','external:']};
let flags=null,enabledModels=[],keyRevision=0;
function showKeys(){
 const list=$('keyList');list.replaceChildren();
 for(const [id,[label,prefix]] of Object.entries(providers)){
  const row=add(list,'div','','row entry'), count=enabledModels.filter(m=>m.startsWith(prefix)).length;
  add(row,'strong',label);
  add(row,'span',flags===null?'Not checked':flags[id]?'Key configured':'No key',flags?.[id]?'green':'');
  add(row,'small',locked&&id!=='openrouter'?'Zero Budget blocks access':count+' enabled');
  const btn=add(row,'button',id==='openrouter'?'Settings':'Models');
  btn.onclick=()=>{$('provider').value=id==='openrouter'?'router':id;selectProvider();$('discover').scrollIntoView({block:'nearest'})};
 }
}
async function checkKeys(){
 const rev=++keyRevision;
 flags=null;showKeys();
 if(!$('key').value.trim()){$('keyNote').textContent='Enter FARM_MODEL_KEY in Management key first.';return}
 $('keyNote').textContent='Checking worker configuration...';
 $('checkKeys').disabled=true;
 try{
  for(let i=0;i<30;i++){
   if(rev!==keyRevision)return;
   const r=await request('/catalog/key-status'+(i?'':'?check=true'),{});
   if(rev!==keyRevision)return;
   if(r.flags){
    flags=r.flags;showKeys();guide();
    $('keyNote').textContent='Worker configuration only. Keys have not been tested with providers. Fetch models, then enable the IDs you want in Developer.';
    return;
   }
   await new Promise(resolve=>setTimeout(resolve,1500));
  }
  throw Error('Worker busy or unavailable. Check again after the build.');
 }catch(e){if(rev===keyRevision)$('keyNote').textContent=e.message}
 finally{if(rev===keyRevision)$('checkKeys').disabled=false}
}
function guide(){
 const p=source(),k=p==='router'?'openrouter':p;
 $('guide').textContent=locked&&p!=='ollama'&&p!=='router'?'Zero Budget blocks this provider.':
  flags?.[k]&&p!=='router'?'Key configured. Fetch models and select Enable. Developer hides paid models in Zero Budget mode.':
  flags?.[k]?'Key configured. OpenRouter Free also requires FARM_OPENROUTER_FREE=1.':
  p==='ollama'||flags?guides[p]:'Check keys to see worker settings. '+guides[p];
}
$('checkKeys').onclick=checkKeys;
$('key').oninput=()=>{++keyRevision;flags=null;$('checkKeys').disabled=false;$('keyNote').textContent='Use Check keys to read worker settings.';showKeys();guide()};
$('key').onkeydown=e=>{if(e.key==='Enter')checkKeys()};
const source=()=>$('provider').value;
async function active(){
 const v=await request('/catalog/active');
 locked=v.locked;enabledModels=v.models;showKeys();guide();
 $('active').textContent=(locked?'Zero Budget · 0 paid tokens — ':'')+(v.models.join(' · ')||'None enabled');
}
function render(){
 const q=$('search').value.toLowerCase().trim(), box=$('items');
 const matches=records.filter(x=>x.name.toLowerCase().includes(q));
 box.replaceChildren();
 $('summary').textContent=(family?family+' · ':'')+matches.length+' matches';
 for(const item of matches.slice(0,100)){
  const row=add(box,'div','','row entry');
  add(row,'strong',item.name);
  if(item.label)add(row,'small',item.label,'green');
  if(item.action){
   const b=add(row,'button',item.action);
   b.onclick=()=>item.run(b);
  }
 }
 if(matches.length>100)add(box,'p','Showing 100 results. Narrow the search to see more.');
}
async function load(action='list',name=''){
 const p=source(),id=++generation;
 clearTimeout(poll);
 $('discover').disabled=true;
 $('summary').textContent='Loading…';
 $('error').textContent='';
 $('items').replaceChildren();records=[];
 $('back').hidden=!family;
 try{
  if(!$('key').value.trim())throw Error('Enter FARM_MODEL_KEY in Management key. Keep provider keys in .env.');
  if(p==='ollama'){
   const v=await request('/catalog/library?family='+encodeURIComponent(family),{});
   if(id!==generation)return;
   records=v.names.map(n=>family?
    {name:n,label:installed.has(n)?'Installed':'',action:installed.has(n)?'Update':'Pull',
     run:b=>{b.disabled=true;$('name').value=n;change('pull',n).finally(()=>b.disabled=false)}}:
    {name:n,action:'View tags',run:()=>{family=n;$('search').value='';load()}});
  }else{
   const v=await request('/catalog/'+p+'/'+action+'?name='+encodeURIComponent(name),{});
   if(id!==generation)return;
   if(v.pending){
    $('summary').textContent='Waiting for worker…';
    poll=setTimeout(()=>load(),2500);
    return;
   }
   if(v.error)$('error').textContent=v.error;
   records=[...new Set([...v.pinned,...v.enabled,...v.names])].map(n=>{
    if(v.pinned.includes(n))return {name:n,label:'Enabled in .env'};
    const on=v.enabled.includes(n);
    return {name:n,label:on?(v.locked?'Saved · blocked':'Enabled'):'',
     action:on?'Disable':v.locked?'':'Enable',run:()=>load(on?'disable':'enable',n)};
   });
   if(action==='enable'||action==='disable'){
    await active();
    if(id===generation)$('guide').textContent=name+(action==='enable'?' enabled. Open Developer to select it. Check Zero Budget if hidden.':' disabled.');
   }
  }
  if(id===generation)render();
 }catch(e){if(id===generation){$('summary').textContent='';$('error').textContent=e.message}}
 finally{if(id===generation)$('discover').disabled=false}
}
function selectProvider(){
 ++generation;clearTimeout(poll);records=[];family='';
 const p=source(),router=p==='router',blocked=locked&&p!=='ollama'&&!router;
 guide();
 $('back').hidden=true;$('search').value='';$('items').replaceChildren();
 $('summary').textContent='';$('error').textContent='';
 $('discover').disabled=blocked;$('discover').hidden=router;
 $('search').hidden=router;
 $('discover').textContent=p==='ollama'?'Load catalog':'Fetch models';
 if(!router&&p!=='ollama'&&$('key').value.trim())load();
}
$('provider').onchange=selectProvider;
$('discover').onclick=()=>load(source()==='ollama'?'list':'refresh');
$('back').onclick=()=>{family='';$('search').value='';load()};
$('search').oninput=render;
active().then(selectProvider).catch(e=>$('error').textContent=e.message);
$('pull').onclick=()=>change('pull',$('name').value);$('refresh').onclick=()=>{refresh();active().catch(e=>$('error').textContent=e.message)};refresh();setInterval(()=>{if(!document.hidden)refresh()},5000)
</script></html>"""
