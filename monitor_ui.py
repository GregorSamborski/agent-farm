PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Agents</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#10171b;color:#eaf1f3;font:15px/1.5 system-ui}main{max-width:1220px;margin:auto;padding:20px 4%}
.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.spread{justify-content:space-between}
h1{font-size:30px;letter-spacing:-1px;margin:6px 0 15px}h2{font-size:19px;margin:0}h3{font-size:15px;margin:20px 0 10px}
button,input,textarea,select{font:inherit;border:1px solid #405057;background:#10191e;color:inherit;padding:9px 12px;border-radius:8px}
button{font-size:14px;cursor:pointer}button:hover,.selected{border-color:#86edbe;background:#243c37}button:disabled{opacity:.55;cursor:default}
.primary{background:#86edbe;color:#0c2922;font-weight:650}.primary:hover{background:#a2ffd8}
.grid{display:grid;grid-template-columns:30% 1fr;gap:16px;align-items:start}article,form,aside{background:#192329;border:1px solid #304047;padding:20px;border-radius:14px;min-width:0;overflow-wrap:anywhere}
aside{padding:12px}aside button{display:block;width:100%;text-align:left;margin-bottom:8px;padding:14px}small,label,.meta{font-size:13px;color:#a7bac3}
label{display:block;margin-bottom:12px}input:not([type=checkbox]),textarea,select{width:100%;display:block;margin-top:5px;font-size:15px}textarea{resize:vertical}
a,.done,.ok{color:#86edbe}.failed,#error,.danger{color:#ffa092}.queued,.running{color:#ffd58b}
#err{margin:8px 0}#error:empty{display:none}#error{padding:10px 0}
pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}details{border-top:1px solid #344348;padding:12px 0}summary{cursor:pointer}
#actions{margin:18px 0}.stats{display:grid;grid-template-columns:1fr 1fr;gap:10px;background:#111b20;border-radius:10px;padding:14px}
@media(max-width:780px){.grid{grid-template-columns:1fr}aside{max-height:200px;overflow:auto}article,form{padding:14px}.stats{grid-template-columns:1fr}}
</style>
<main><div class="row spread"><h1>Agents</h1><div class="row"><button id="template">RSS example</button><button class="primary" id="create">+ New agent</button></div></div>
<div id="error" role="alert"></div>
<div class="grid"><aside id="list"></aside><div>
<article id="view"><h2>Monitor a public source</h2><p>Create an agent or try the RSS example. Run it once, review the results and start a schedule when ready.</p></article>
<form id="editor" hidden>
<h2 id="heading"></h2><p class="meta">New agents start paused. Editing sources, model, memory or instructions resets saved fingerprints.</p>
<label>Name<input name="name" required maxlength="64"></label>
<label>Description<input name="description" maxlength="200"></label>
<label>Instructions<textarea name="prompt" rows="5" required maxlength="1800"></textarea></label>
<label>Public URLs · one per line · up to 3<textarea name="sources" rows="3" required placeholder="https://example.org/feed.xml"></textarea>RSS, Atom or static HTML. Reads the first 5 entries per feed. Follows article links for new entries. Static HTML or JavaScript rendering. HTTP blocks are not retried in Chromium.</label>
<div class="row"><label>Analyst<select name="model" required></select></label>
<label>Reviewer<select name="reviewer"></select></label>
<label>Reader<select name="reader"><option value="auto">Auto</option><option value="http">HTTP only</option><option value="browser">Browser</option></select></label>
<label>Interval in minutes<input type="number" min="15" max="10080" name="minutes" required></label>
<label>Temperature<input type="number" min="0" max="1" step=".01" name="temperature" required></label></div>
<div class="row">
<label>Analyst output tokens<input name="analyst_limit" type="number" min="256" max="8192" required></label>
<label>Reviewer output tokens<input name="reviewer_limit" type="number" min="256" max="8192" required></label>
<label><input name="retry_once" type="checkbox"> Retry once per stage</label></div>
<small>Thinking counts towards the limit. A truncated reply is retried with thinking off (GPT-OSS low). Limits share the context with the input.</small>
<div class="row"><label><input type="checkbox" name="memory"> Skip seen content</label><label><input type="checkbox" name="thinking"> Analyst thinking</label><label><input type="checkbox" name="review_thinking"> Reviewer thinking</label></div>
<div class="row"><button class="primary">Save agent</button><button type="button" id="cancel">Cancel</button></div>
</form>
</div></div></main>
<script>
const $=id=>document.getElementById(id),form=$('editor'),f=form.elements;
let agents=[],key=null,editing=false,models=[],pending=false,version=0,signature='';
const empty=$('view').innerHTML;
const date=t=>t?new Date(t*1000).toLocaleString():'-';
function add(root,tag,text='',cls=''){let e=document.createElement(tag);e.className=cls;e.textContent=text;root.append(e);return e}
function btn(root,name,fn,cls=''){let b=add(root,'button',name,cls);b.onclick=fn;return b}
function err(e){$('error').textContent=e.message}
async function api(url,data){
 const res=await fetch(url,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{cache:'no-store'});
 const value=await res.json();
 if(!res.ok)throw Error(Array.isArray(value.detail)?value.detail.map(v=>v.msg).join(', '):value.detail||res.status);
 return value
}
function edit(m,example=false){
 editing=true;version++;$('error').textContent='';$('view').hidden=true;form.hidden=false;
 $('heading').textContent=m?'Edit agent':'Create agent';
 const cfg=m?.config||{name:example?'Technology digest':'',description:'',sources:example?['https://feeds.bbci.co.uk/news/technology/rss.xml']:[],prompt:example?'Summarise the new technology headlines in Polish. Rank them by relevance to UK broadband and mobile customers. Flag unrelated stories. Cite the item number for each claim.':'',minutes:60,temperature:0.2,memory:true,thinking:false,model:models[0]||'qwen3:8b'};
 f.analyst_limit.value=4096;f.reviewer_limit.value=4096;f.retry_once.checked=true;form.dataset.key=m?.id||'';f.model.replaceChildren();f.reviewer.replaceChildren(new Option('Same as analyst',''));f.reader.value='auto';f.review_thinking.checked=false;
 for(const x of new Set([...models,cfg.reviewer]))if(x)f.reviewer.add(new Option(x,x));
 for(const x of new Set([cfg.model,...models]))f.model.add(new Option(x,x));
 for(const [k,v] of Object.entries(cfg)){const el=f.namedItem(k);if(typeof v==='boolean')el.checked=v;else el.value=Array.isArray(v)?v.join('\n'):v}
 f.namedItem('name').focus()
}
function closeEditor(){editing=false;form.hidden=true;$('view').hidden=false;signature='';refresh()}
$('create').onclick=()=>edit(null);$('template').onclick=()=>edit(null,true);$('cancel').onclick=closeEditor;
form.onsubmit=async e=>{
 e.preventDefault();if(pending)return;
 const data=Object.fromEntries(new FormData(form));data.sources=data.sources.split('\n').map(x=>x.trim()).filter(Boolean);
 data.retry_once=f.retry_once.checked;data.review_thinking=f.review_thinking.checked;data.thinking=f.thinking.checked;data.memory=f.memory.checked;
 pending=true;
 try{key=(await api('/monitors'+(form.dataset.key?'/'+form.dataset.key+'/edit':''),data)).id;closeEditor()}catch(e){err(e)}finally{pending=false}
};
async function action(op){
 if(pending||op==='delete'&&!confirm('Delete this agent, all findings including saved ones, its memory and all its runs?'))return;
 pending=true;version++;$('error').textContent='';
 try{const x=await api('/monitors/'+key+'/'+op,{});if(op==='clone')key=x.id;if(op==='delete')key=null;signature='';await refresh()}catch(e){err(e)}finally{pending=false}
}
function display(m,logs){
 const v=$('view');v.replaceChildren();let top=add(v,'div','','row spread');add(top,'h2',m.config.name);add(top,'span',m.active?'Scheduled':'Paused',m.active?'ok':'meta');
 add(v,'p',m.config.description||m.config.prompt,'meta');
 let bar=add(v,'div','','row');bar.id='actions';
 const busy=['queued','running'].includes(m.status);
 btn(bar,'Run now',()=>action('run'),'primary').disabled=busy;
 btn(bar,m.active?'Pause':'Start',()=>action(m.active?'pause':'start'));
 btn(bar,'Edit',()=>edit(m)).disabled=busy;btn(bar,'Clone',()=>action('clone'));btn(bar,'Delete',()=>action('delete'),'danger').disabled=busy;
 let stats=add(v,'div','','stats');
 for(const [label,value] of [['Last queued',date(m.last)],['Next check',m.active?(m.due<=Date.now()/1000?'Due now':date(m.due)):'Paused'],['Analyst',m.config.model],['Reviewer',m.config.reviewer||m.config.model],['Reader',m.config.reader||'auto'],['Memory',m.config.memory?m.known+' fingerprints':'Off'],['Interval',m.config.minutes+' min'],['Sources',m.config.sources.length]]){
 let box=add(stats,'div');add(box,'small',label);add(box,'div',value)}
 add(v,'h3','Run history · last 50');
 if(!logs.length)add(v,'p','Run now to check your sources. Start enables automatic checks.','meta');
 for(const [n,run] of logs.entries()){
 const d=add(v,'details');d.open=n===0;const r=run.result;
 add(d,'summary',date(run.created)+' · '+run.status+(r?' · '+r.new+' new / '+r.checked+' checked':''),run.status);
 if(run.error)add(d,'p',run.error,'failed');
 if(!r)continue;
 if(r.incomplete)add(d,'p',r.incomplete+' incomplete reviews · drafts retained','queued');
 for(const x of r.warnings||[])add(d,'p',x.source+' · '+x.warning,'queued');
 for(const x of r.errors)add(d,'p',x.source+' · '+x.error,'failed');
 if(r.metrics){const m=r.metrics;add(d,'small',r.findings+' findings · '+m.seconds+' s · '+m.input+' input / '+m.output+' output tokens · '+(m.rate??'-')+' tok/s')}
 if(r.report){const box=add(d,'div',r.report);const render=()=>{if(d.open&&!box.dataset.loaded){box.dataset.loaded='1';fetch('/markdown',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:r.report})}).then(x=>x.ok?x.text():null).then(html=>{if(html)box.innerHTML=html}).catch(()=>{})}};d.ontoggle=render;render()}
 for(const [i,x] of r.sources.entries()){
 const a=add(add(d,'p'),'a','['+(i+1)+'] '+x.title);if(/^https?:\/\//i.test(x.url))a.href=x.url;a.target='_blank';a.rel='noopener noreferrer'}
 }
}
async function refresh(){
 if(editing)return;const n=++version;
 try{
 const list=await api('/monitors');if(n!==version)return;agents=list;
 const m=list.find(x=>x.id===key)||list[0];key=m?.id||null;
 const logs=m?await api('/monitors/'+key+'/runs'):[];
 if(n!==version)return;
 let sig=JSON.stringify([list,key,logs[0]?.status]);if(sig===signature)return;signature=sig;
 $('list').replaceChildren();if(!list.length)add($('list'),'small','No agents yet');
 for(const x of list){
 const b=btn($('list'),'',()=>{if(editing||pending)return;key=x.id;refresh()},x.id===key?'selected':'');
 add(b,'div',x.config.name);add(b,'small',(x.active?'Every '+x.config.minutes+' min':'Paused')+' · '+x.status,x.status)}
 if(m)display(m,logs);else $('view').innerHTML=empty
 }catch(e){err(e)}
}
api('/local-models').then(xs=>models=xs).catch(err);refresh();setInterval(()=>{if(!pending&&!document.hidden)refresh()},5000)
</script></html>"""
