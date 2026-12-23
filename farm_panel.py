"""Local web console for Agent Farm."""
from fastapi.responses import HTMLResponse
from jobs import engine, tasks, c, s


def mount_panel(app):
    @app.get("/console", response_class=HTMLResponse, include_in_schema=False)
    def index():
        return HTMLResponse(PAGE, headers={"Cache-Control": "no-store"})

    @app.get("/panel/input/{key}")
    def task_input(key: str):
        with engine.connect() as db:
            return {"text": db.scalar(s.select(tasks.c.text).where(c.id == key))}


PAGE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent Farm | Console</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#10171b;color:#ecf3f5;font:15px/1.5 system-ui}
main,header{max-width:1220px;margin:auto;padding:22px 4%}header,.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid #304047}b{font-size:20px;letter-spacing:-.6px}
i{display:inline-block;width:7px;height:20px;transform:skew(-20deg);background:#82efbd;box-shadow:10px 0 #48b892;margin-right:20px;vertical-align:middle}
h1{font-size:30px;letter-spacing:-1px;margin:6px 0 22px}h2{font-size:18px;margin:0}small,label,.meta,a{color:#a7bac3;font-size:13px}
a{margin-left:18px}article{background:#192329;border:1px solid #304047;border-radius:14px;padding:22px;min-width:0}
.grid{display:grid;grid-template-columns:1fr 1.1fr;gap:18px;margin-bottom:18px}
button,select,textarea{font:inherit;color:inherit;background:#10191e;border:1px solid #405057;border-radius:8px;padding:9px 13px}
select,textarea{display:block;width:100%;margin:6px 0 14px}label{display:block;margin-top:14px}
textarea{height:158px;resize:vertical}button{cursor:pointer;font-size:14px}button:hover,select:hover{border-color:#82efbd}
button:disabled{opacity:.5;cursor:default}#run{background:#86edbe;color:#0c2922;font-weight:700;padding:10px 20px}
.done,#health{color:#86edbe}.failed,#err,#health.off{color:#ffa5a1}.queued,.running{color:#ffd58b}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#10191e;border-radius:9px;padding:16px;font:14px/1.65 monospace;max-height:360px;overflow:auto}
#info{margin-top:16px;overflow-wrap:anywhere}#list{margin-top:15px;max-height:420px;overflow:auto}
.job{display:grid;grid-template-columns:1fr 1fr 1fr 1.4fr;text-align:left;width:100%;background:transparent;border:1px solid transparent;border-top-color:#304047;border-radius:5px;padding:12px 8px;gap:6px}
.active{background:#233b38}.job span:last-child{text-align:right}#err{margin:10px 0}summary{cursor:pointer;color:#b9d1da}
@media(max-width:760px){.grid{grid-template-columns:1fr}.job{grid-template-columns:1fr 1fr}.job span:last-child{text-align:left}article{padding:15px}}
</style>
<header style="display:none"><b><i></i>Agent Farm</b><div><span id="health">Connecting...</span><a href="/docs">API docs</a></div></header>
<main><h1>Task console</h1><div id="err" role="alert"></div>
<div class="grid"><article><div class="row"><h2>New task</h2><button id="sample">Load example</button></div>
<label>Agent<select id="agent"></select></label>
<label>Source text<textarea id="source" maxlength="4000" placeholder="Paste text here..."></textarea></label>
<div class="row"><small id="count">0 / 4000</small><button id="run" disabled>Run task ↗</button></div></article>
<article><div class="row"><h2>Result</h2><span id="state"></span></div>
<div class="meta" id="info">Select a task below or run a new one.</div>
<pre id="out">Waiting for a task...</pre>
<div class="row"><button id="copy" disabled>Copy result</button><button id="reuse" disabled>Use as new task</button></div>
<details><summary style="margin-top:16px">Original input</summary><pre id="input"></pre></details></article></div>
<article><div class="row"><h2>Recent tasks</h2><small>Last 50 · Updates every 3 seconds</small></div><div id="list"></div></article></main>
<script>
const el=id=>document.getElementById(id), txt=(id,v)=>el(id).textContent=v;
let selected='',current=null,busy=false,seq=0;
async function api(path,opts){
 const r=await fetch(path,{cache:'no-store',...opts});
 if(!r.ok)throw Error('HTTP '+r.status+' '+path);
 return r.json()
}
function count(){txt('count',el('source').value.length+' / 4000');
 el('run').disabled=busy||!el('agent').value||!el('source').value.trim()}
el('source').oninput=count;
el('sample').onclick=()=>{
 el('source').value=el('agent').value==='offer'?'Plusnet Full Fibre 500 offers 500 Mbps download and 75 Mbps upload for £27.99 a month on a 24-month contract. No activation fee. Monthly price increases by £3 every April.':'A library is opening a new reading room on Monday. It will offer 24 desks and free Wi-Fi. Opening hours are 9 am to 6 pm.';
 count()
};
el('run').onclick=async()=>{
 busy=true;count();txt('err','');
 try{const task=await api('/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({agent:el('agent').value,text:el('source').value})});
 selected=task.id;await refresh()}catch(e){txt('err',e.message+' - check history before retrying.')}
 finally{busy=false;count()}
};
el('reuse').onclick=()=>{el('agent').value=current.agent;el('source').value=el('input').textContent;count();el('source').focus()};
el('copy').onclick=async()=>{try{await navigator.clipboard.writeText(el('out').textContent);txt('copy','Copied');setTimeout(()=>txt('copy','Copy result'),1400)}catch{txt('err','Select the result and press Ctrl+C.')}};
async function refresh(){
 const n=++seq;
 try{
 const [h,rows]=await Promise.all([api('/health'),api('/tasks')]);if(n!==seq)return;
 if(!el('agent').length){for(const a of h.agents)el('agent').add(new Option(({offer:'Extract broadband offer',summary:'Summarise text'})[a]||a,a));count()}
 txt('health','● API online');el('health').className='';
 if(!selected&&rows.length)selected=rows[0].id;
 const list=el('list');list.replaceChildren();if(!rows.length)txt('list','No tasks yet.');
 for(const r of rows){
 const b=document.createElement('button');b.className='job'+(selected===r.id?' active':'');
 for(const v of [r.agent,r.status,r.id.slice(0,8),new Date(r.created*1000).toLocaleString()]){
 const cell=document.createElement('span');cell.textContent=v;if(v===r.status)cell.className=r.status;b.append(cell)}
 b.onclick=()=>{selected=r.id;refresh()};list.append(b)}
 if(!selected)return;
 if(current?.id===selected&&['done','failed'].includes(current.status))return;
 const [r,src]=await Promise.all([api('/tasks/'+selected),api('/panel/input/'+selected)]);if(n!==seq)return;
 current=r;txt('info',r.agent+' · '+r.id+' · Attempts '+r.attempts);
 txt('state',r.status);el('state').className=r.status;txt('input',src.text);
 txt('out',r.result?.summary??(r.result?JSON.stringify(r.result,null,2):r.error||'Waiting for worker...'));
 el('copy').disabled=!r.result;el('reuse').disabled=!src.text||['monitor','benchmark'].includes(r.agent);
 }catch(e){if(n===seq){txt('health','● '+e.message);el('health').className='off'}}
}
refresh();setInterval(refresh,3000)
</script></html>"""
