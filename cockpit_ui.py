PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent Farm</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#eaf1f3;background:#10171b;font:15px/1.5 system-ui}
header{background:#152025;border-bottom:1px solid #2e4048}nav,main{max-width:1220px;margin:auto;padding:0 4%}
nav,.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}nav{min-height:74px;gap:6px}strong{font-size:20px;margin-right:22px;letter-spacing:-.7px}strong:before{content:"//";color:#82efbd;font:bold italic 26px monospace;margin-right:10px}
button,a,textarea{font:inherit;color:inherit}button,a{background:none;cursor:pointer;border:none;padding:9px 14px;text-decoration:none;border-radius:8px;color:#afc0c6;font-weight:550;font-size:14px}
button:hover,a:hover,.on{background:#233e37;color:#99f2c7}button:disabled{opacity:.5;cursor:default}
.primary{color:#10251c;background:#86edbe}.primary:hover{color:#10251c;background:#abffda}
.row{justify-content:space-between}small,.muted{color:#a1b6c0;font-size:13px}nav small{margin-left:auto}
h1{font-size:30px;letter-spacing:-1px;margin:26px 0 20px}h2{font-size:17px;margin:0 0 14px}
.cards,.lower,#layout{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}
article,aside,.box{background:#192329;border:1px solid #304047;border-radius:15px;padding:22px;min-width:0}
.value{font-size:30px;letter-spacing:-1px;margin:9px 0;font-weight:600}
.track{background:#314048;height:5px;border-radius:8px;margin:16px 0 10px;overflow:hidden}
.track div{height:100%;background:#83e8bc}
.lower{grid-template-columns:1.55fr 1fr;margin:18px 0}.line{padding:13px 0;border-top:1px solid #304047;overflow-wrap:anywhere}
.good,.done{color:#84edbd}.failed,#error{color:#ffa092}.queued,.running{color:#ffdc91}
#layout{grid-template-columns:250px 1fr;height:calc(100dvh - 190px);min-height:450px}
aside{overflow:auto;padding:12px}aside button{display:block;width:100%;text-align:left;overflow-wrap:anywhere;margin-bottom:4px}
.box{display:flex;flex-direction:column;min-height:0}#log{flex:1;overflow:auto;padding-right:6px}
.msg{white-space:pre-wrap;overflow-wrap:anywhere;margin:5px 0 20px}.mine{background:#243c37;border-radius:12px;padding:13px 16px}
textarea{background:#0e171c;border:1px solid #44585e;border-radius:12px;padding:14px;width:100%;resize:vertical;margin:10px 0;min-height:70px}
iframe{width:100%;height:calc(100dvh - 84px);border:0}#error{margin:10px auto}#error:empty{display:none}
@media(max-width:800px){nav{height:auto;gap:3px;padding-block:10px}nav strong{width:100%}nav small{display:none}.cards{grid-template-columns:1fr 1fr}.lower,#layout{grid-template-columns:1fr}#layout{height:auto}aside{max-height:125px}.box{height:65dvh}article,.box{padding:14px}.value{font-size:23px}nav a{padding:6px 5px;font-size:12px}}
pre{white-space:pre-wrap} @media(max-width:1200px){nav{height:auto;gap:4px;padding-block:10px}nav small{display:none}nav a{font-size:12px;padding:5px}} #chatModel{font:inherit;color:inherit;background:#10191e;border:1px solid #405057;border-radius:8px;padding:8px;max-width:min(360px,65vw)}#modelRefresh{border:1px solid #405057}#modelNotice{color:#ffd58b}#chatTools{margin-left:auto}@media(max-width:800px){#chatTools{width:100%;margin-bottom:10px}}
</style>
<header><nav><strong>Agent Farm</strong><a href="#dashboard">Dashboard</a><a href="#developer">Developer</a><a href="#agents">Agents</a><a href="#findings">Findings</a><a href="#chat">Chat</a><a href="#tasks">Tasks</a><a href="#models">Models</a><a href="#benchmark">Benchmark</a><a href="#statistics">Statistics</a><small>v0.29.8</small><a href="/docs">API docs ↗</a></nav></header>
<main><div id="error" role="alert"></div>
<section id="dashboard"><div class="row"><h1>Overview</h1><small id="stamp"></small></div>
<div class="cards" id="cards"></div><div class="lower"><article><div class="row"><h2>Recent tasks</h2><a href="#tasks">Open console →</a></div><div id="recent"></div></article>
<article><h2>Local inference</h2><div id="model"></div><a class="primary" style="display:inline-block;margin-top:12px" href="#chat">Open chat →</a></article></div>
<small>System readings visible to the API container · N/A means no sensor data · Refreshes every 5 seconds</small></section>
<section id="chat" hidden><div class="row"><h1>Chat</h1><div class="row" id="chatTools"><label>Model <select id="chatModel" disabled></select></label><button id="modelRefresh">Refresh models</button></div><button class="primary" id="new">+ New chat</button></div>
<div id="modelNotice" role="status"></div><div id="layout"><aside id="threads"></aside><div class="box"><div id="log"></div>
<textarea id="question" maxlength="4000" rows="2" placeholder="Ask your local model..."></textarea>
<div class="row"><small id="hint">Enter to send · Shift + Enter for a new line</small><button class="primary" id="send">Send ↑</button></div></div></div></section></main>
<iframe hidden id="developer" title="Developer"></iframe><iframe hidden id="models" title="Models"></iframe><iframe hidden id="statistics" title="Model statistics"></iframe><iframe hidden id="benchmark" title="Benchmark"></iframe><iframe hidden id="findings" title="Findings"></iframe><iframe hidden id="agents" title="Agent studio"></iframe><iframe hidden id="tasks" title="Task console"></iframe>
<script>
const $=id=>document.getElementById(id);
function add(root,tag,text='',cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=text;root.append(e);return e}
async function request(path,data){
 const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'});
 if(!r.ok){const v=await r.json().catch(()=>({}));throw Error(typeof v.detail==='string'?v.detail:'HTTP '+r.status)}
 return r.json()
}
function line(root,l,v,cls=''){const e=add(root,'div','','row line');add(e,'span',l);add(e,'span',v,cls)}
function unit(v,u){return v==null?'N/A':v+u}
function card(label,value,pct,caption){
 let e=add($('cards'),'article');add(e,'small',label);add(e,'div',value,'value');
 let bar=add(e,'div','','track');add(bar,'div').style.width=Math.min(100,pct||0)+'%';add(e,'small',caption)
}
let page,key=null,busy=false,version=0;
function error(e){$('error').textContent=e.message}
async function dashboard(){
 if(page!=='dashboard')return;
 try{
 const [d,rows]=await Promise.all([request('/overview'),request('/tasks')]);if(page!=='dashboard')return;
 $('error').textContent='';const h=d.hardware,c=d.counts;
 $('cards').replaceChildren();
 card('CPU utilisation',unit(h.cpu,'%'),h.cpu,'System average');
 card('RAM used',unit(h.ram,' GiB'),100*h.ram/h.total,'Total '+unit(h.total,' GiB'));
 card('GPU utilisation',unit(h.gpu,'%'),h.gpu,'Edge '+unit(h.temp,'°C')+' · Hotspot '+unit(h.hot,'°C'));
 card('VRAM used',unit(h.vram,' GiB'),100*h.vram/h.vtotal,'Total '+unit(h.vtotal,' GiB')+' · '+unit(h.power,' W'));
 $('recent').replaceChildren();$('model').replaceChildren();
 line($('recent'),'Queued '+(c.queued||0)+' · Running '+(c.running||0),'Done '+(c.done||0)+' · Failed '+(c.failed||0),'muted');
 for(let r of rows.slice(0,5))line($('recent'),r.agent+' · '+new Date(1000*r.created).toLocaleString(),r.status,r.status);
 line($('model'),'Ollama',d.online?'Online':'Offline',d.online?'good':'failed');
 line($('model'),'Default model',d.model);line($('model'),'In memory',d.loaded.join(', ')||(d.online?'Idle':'N/A'));
 $('stamp').textContent='Updated '+new Date().toLocaleTimeString()
 }catch(e){if(page==='dashboard')error(e)}
}
function message(label,text,mine=false){add($('log'),'small',label);const box=add($('log'),'div',text,mine?'msg mine':'msg');if(!mine)fetch('/markdown',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})}).then(r=>r.ok?r.text():null).then(html=>{if(html){box.style.whiteSpace='normal';box.innerHTML=html}}).catch(()=>{});$('log').scrollTop=$('log').scrollHeight}
function reply(r){message(r.model+(r.rate?' · '+r.rate+' tok/s':''),r.answer)}
const picker=$('chatModel');
let loadingModels=false;
function controls(){
 picker.disabled=busy||loadingModels||!picker.options.length;
 $('modelRefresh').disabled=busy||loadingModels;
 $('send').disabled=picker.disabled||!picker.value;
}
function rememberModel(){try{localStorage.setItem('agentFarm.chatModel',picker.value)}catch{}}
picker.onchange=() => {rememberModel();$('modelNotice').textContent='';controls()};
async function updateModels(){
 if(loadingModels||busy)return;
 loadingModels=true;controls();
 let last=picker.value;
 try{last=last||localStorage.getItem('agentFarm.chatModel')}catch{}
 try{
 const data=await request('/chat/models');
 picker.replaceChildren();
 for(const model of data.models)picker.add(new Option(model,model));
 const next=last||data.default;
 if(data.models.includes(next))picker.value=next;
 else if(data.models.length){picker.add(new Option('Choose a model',''),0);picker.value=''}
 $('modelNotice').textContent=!data.models.length?'No local models available. Refresh after downloading.':!picker.value?'Choose an installed model before sending.':'';
 }catch(e){picker.replaceChildren();$('modelNotice').textContent=e.message}
 finally{loadingModels=false;controls()}
}
$('modelRefresh').onclick=updateModels;
async function openChat(id){
 if(busy)return;
 const n=++version;key=id;$('question').value='';$('log').replaceChildren();$('threads').replaceChildren();
 busy=true;controls();
 try{
 let [ts,ms]=await Promise.all([request('/threads'),id?request('/threads/'+id):[]]);if(n!==version)return;
 for(let t of ts){let b=add($('threads'),'button',t.title,t.thread===id?'on':'');b.onclick=()=>openChat(t.thread)}
 if(!ts.length)add($('threads'),'small','Saved chats will appear here.');
 if(!id)message('Local chat','Start a conversation. History is shared with everyone who can open this panel. The model sees up to eight recent exchanges.');
 for(let m of ms){message('You',m.question,true);reply(m)}
 $('question').focus()
 }catch(e){error(e)}finally{busy=false;controls()}
}
$('new').onclick=()=>openChat(null);
$('send').onclick=async()=>{
 const q=$('question'),text=q.value.trim();if(!text||busy||loadingModels||!picker.value)return;
 busy=true;controls();q.disabled=true;$('new').disabled=true;$('send').disabled=true;$('error').textContent='';
 $('hint').textContent=picker.value+' · Generating a reply...';message('You',text,true);
 try{const r=await request('/chat',{thread:key,text,model:picker.value});key=r.thread;q.value='';reply(r);
 busy=false;await openChat(key)
 }catch(e){error(e);message('Request failed',e.message)}
 finally{busy=false;controls();q.disabled=false;$('new').disabled=false;$('hint').textContent='Enter to send · Shift + Enter for a new line';q.focus()}
};
$('question').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('send').click()}};
function route(){
 const ids=['dashboard','developer','agents','findings','chat','tasks','models','benchmark','statistics'];page=ids.includes(location.hash.slice(1))?location.hash.slice(1):'dashboard';
 $('error').textContent='';for(const id of ids){$(id).hidden=page!==id;document.querySelector('a[href="#'+id+'"]').classList.toggle('on',id===page)}
 if(page==='findings'){if(!$('findings').src)$('findings').src='/inbox';else $('findings').contentWindow.loadFindings?.()}
 if(page==="developer"){
  if(!$("developer").src)$("developer").src="/developer";
  else $("developer").contentWindow.reloadCatalog?.();
 }
 if(page==='models'&&!$('models').src)$('models').src='/models-panel';
 if(page==='statistics')$('statistics').src='/statistics';
 if(page==='benchmark'&&!$('benchmark').src)$('benchmark').src='/bench';
 if(page==='agents'&&!$('agents').src)$('agents').src='/studio';
 if(page==='tasks'&&!$('tasks').src)$('tasks').src='/console';
 if(page==='chat'){updateModels();if(!$('log').childElementCount)openChat(null)}
 dashboard()
}
onhashchange=route;route();setInterval(dashboard,5000)
</script></html>"""
