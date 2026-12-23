PAGE=r"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Developer</title><style>
*{box-sizing:border-box}body{margin:0 auto;padding:24px 4%;max-width:1220px;color:#eaf1f3;background:#10171b;font:15px/1.5 system-ui}
main{display:grid;grid-template-columns: minmax(310px,36%) 1fr;gap:18px}article,form{padding:21px;min-width:0;background:#192329;border:1px solid #304047;border-radius:16px;margin-bottom:16px}
h1,h2{margin:0;letter-spacing:-.03em}h2{font-size:18px}label,small,p{color:#abc0c8}small,label{display:block;font-size:13px;margin:12px 0 5px}
button,input,textarea,select,a{font:inherit;background:#10171b;border:1px solid #3a5057;border-radius:8px;color:inherit;padding:10px 12px}
button,a{cursor:pointer;text-decoration:none;font-size:14px}button:hover,a:hover{border-color:#86edbe}input,textarea,select,#jobs button,img{width:100%}textarea{resize:vertical;min-height:150px}
.row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:15px}.primary{background:#86edbe;color:#10251c;font-weight:650}button:disabled{opacity:.5}
#jobs button{text-align:left;margin-top:8px;overflow-wrap:anywhere}.selected{background:#203c34;border-color:#76dfb1}#jobs small{margin:2px 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#10171b;padding:12px;max-height:420px;overflow:auto}summary{cursor:pointer;color:#a6d9cd;padding:8px 0}
img{border-radius:8px;background:white}#out{overflow-wrap:anywhere;align-self:start}.done{color:#86edbe}.failed,#error{color:#ffac97}.running,.queued{color:#ffd191}
@media(max-width:760px){main{display:flex;flex-direction:column}#out{width:100%}#jobs{max-height:150px;overflow:auto}}
.queue{border:1px solid #36464b;border-radius:12px;padding:14px;margin:18px 0;background:#111b20}.ticket{border-top:1px solid #304147;padding:12px 0;overflow-wrap:anywhere}.ticket small,.ticket span{display:block;margin-top:5px}.ticket span{font-size:14px;color:#c5d5da}.ticket b{color:#8aecc6}.ticket[data-state=active]{border-left:3px solid #8aecc6;padding-left:12px}.queue progress{display:block;width:100%;margin:12px 0;accent-color:#8aecc6}.ticket[data-state=queued]{opacity:.78}
.boss{background:#102923;border-left:4px solid #86edbe;border-radius:8px;padding:14px 18px;margin:16px 0}.boss b{color:#86edbe}.boss p{color:#eefaf6;margin:8px 0 0}.boss small{margin:4px 0}
#votes label{margin:4px 0;overflow-wrap:anywhere}#votes input,input[type=checkbox]{width:auto}.ticket[data-state=blocked]{color:#ffac97}
.activity{margin:16px 0;padding:16px;border:1px solid #335968;border-radius:12px;background:#10212a}
.activity b{color:#8edcfa}.activity p{margin:6px 0;color:#eaf1f3}.activity small{margin:4px 0}
.clocks{display:flex;flex-wrap:wrap;gap:12px 26px;margin-top:12px;padding-top:10px;border-top:1px solid #31515d}
.clocks strong{font:600 19px ui-monospace,monospace;color:#e2f6ff}
.counts{display:flex;flex-wrap:wrap;gap:12px 24px;margin:12px 0;padding:10px 0;border-block:1px solid #35464e}.counts b{font-variant-numeric:tabular-nums;margin-left:10px}
button.removeProject{color:#ffac98;background:#271c1c;border-color:#764239;margin-top:14px;width:auto}button.removeProject:disabled{opacity:.5}
.modelPair{display:grid;grid-template-columns:minmax(0,4fr) minmax(84px,1fr);gap:10px;align-items:end}
.modelPair>div,.modelPair select{min-width:0;width:100%}.modelPair select{height:44px}
.modelPair>div:last-child select{padding-inline:6px;font-size:13px}
.modelPair select:disabled{color:#97a4a8;background:#242d32;border-color:#374247;opacity:1;cursor:not-allowed}
</style>
<div class="row"><h1>Developer</h1><span>Web · Python CLI</span></div>
<div id="error" role="alert"></div>
<main><div><form id="form"><div class="row"><h2 id="title">New project</h2><button type="button" id="example">Example</button></div>
<label for="kind">Project type</label><select id="kind"><option value="web">Web · HTML / CSS / JS</option><option value="python">Python CLI · unittest</option></select>
<label for="name">Project name</label><input id="name" maxlength="80" required placeholder="Orbit runner">
<label for="prompt">Brief or requested changes</label><textarea id="prompt" maxlength="2500" minlength="3" required placeholder="Describe the interface, controls and expected behaviour."></textarea>
<div id="project-manager">
<label for="manager">Sztygar (Project Manager)</label><select id="manager"><option value="">Off · standard planning</option></select>
<small>Manager assigns tasks and checks each result. A numbered list of 2 to 6 lines fixes the order. The manager never edits files.</small>
</div>
<label for="model">Developer model</label><select required id="model"></select>
<div id="team" hidden><label for="alternate">Second developer</label><select id="alternate"><option value="">Off · one developer</option></select>
<label for="third">Third developer</label><select id="third"><option value="">Off</option></select>
<label><input id="skipBlocked" type="checkbox" checked> Continue with independent tasks after three developers fail</label>
<label><input id="multi" type="checkbox"> Multi-model review</label>
<div id="panelBox" hidden><small>Existing projects only. Main reviewer plus selected models, one at a time. Uses the build time budget.</small>
<button type="button" id="allVotes">Select all</button> <button type="button" id="noVotes">Clear choices</button><div id="votes"></div></div>
</div>
<label for="reviewer">Code reviewer</label><select id="reviewer"><option value="">Off</option></select>
<label for="diagnostician">Final reviewer + failure analyst · thinking when supported</label>
<select id="diagnostician"><option value="">Off</option></select>
<label for="restarts">Automatic restarts (0-10, shared with final review)</label>
<input id="restarts" type="number" min="0" max="10" value="0" required disabled>
<small id="retryHelp">Off · no automatic restarts</small>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px"><div><label for="minutes">Minutes (1-240)</label><input id="minutes" type="number" min="1" max="240" required value="15"></div>
<div><label for="repairs">Repairs (0-50)</label><input id="repairs" type="number" min="0" max="50" required value="3"></div></div>
<small>Each step gets one attempt. Repairs are shared across steps. Time is checked between stages.</small>
<label><input style="width:auto" id="verbose" type="checkbox"> Include patch excerpts in logs</label><small>Logs are shared on the LAN. Do not include secrets.</small>
<label for="teamRules">Shared instructions · all agents</label>
<textarea id="teamRules" rows="3" maxlength="1200" style="min-height:75px;height:85px" placeholder="Optional rules for this project and its revisions"></textarea>
<div id="webOptions">
<label><input id="lockHtml" type="checkbox" checked style="width:auto"> Lock index.html</label>
<small id="lockHelp">After initial creation, edit only app.js and style.css. Keep game text and graphics on canvas. Preserve existing features.</small>
<label><input style="width:auto" id="game" type="checkbox"> Canvas game · Space + arrows</label>
<label><input style="width:auto" id="lives" type="checkbox"> Orbit QA · 3 collisions + restart</label>
<small>Requires ship, asteroids, lives, score, running and gameOver globals. Enables canvas checks.</small>
</div><label><input style="width:auto" id="audit" type="checkbox"> Review only · keep source unchanged</label>
<details><summary>Import files</summary><small>Web: index.html, style.css and app.js. Python: main.py and test_main.py. Build imports selected files before editing. Import version only saves them as a base.</small><input type="file" id="importFiles" multiple><button type="button" id="importBtn">Import version</button></details>
<p id="parent"></p><div class="row"><button id="submit" class="primary">Build project ↗</button><button type="button" id="reset">Clear</button></div>
<small>Python runs unittest offline in Pyodide. Standard library only. Progress is saved on the farm. You can close this tab.</small></form>
<article><h2>Projects &amp; versions</h2><small id="removeNotice" role="status"></small><div id="jobs"></div><div id="removeAll"></div></article></div>
<article id="out"><h2>Build preview</h2><p>Choose Example or describe a project. The worker plans it, writes source files and runs checks in Chromium.</p></article></main>
<script>
const $=id=>document.getElementById(id);
let operation='auto',key='',parentId='',last='',busy=false;
function add(el,tag,text,cls=''){let x=document.createElement(tag);x.textContent=text;x.className=cls;el.append(x);return x}
async function request(path,data){const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const v=await r.json();if(!r.ok)throw Error(typeof v.detail==='string'?v.detail:JSON.stringify(v.detail));return v}
function error(e){$('error').textContent=e.message}
function kindChanged(){const py=$('kind').value==='python';$('webOptions').hidden=py;if(py){$('lives').checked=false;$('game').checked=false}}
$('kind').onchange=()=>{clearForm();kindChanged()};
$('importFiles').onchange=()=>{$('submit').textContent=$('importFiles').files.length?'Import and build':'Build project'};
function clearForm(){operation='auto';$('lockHtml').checked=true;$('teamRules').value='';lockView();$('importFiles').value='';$('lives').checked=false;$('audit').checked=false;$('game').checked=false;$('submit').textContent='Build project ↗';parentId='';$('parent').textContent='';$('name').value='';$('prompt').value='';$('title').textContent='New project';teamView()}
$('reset').onclick=clearForm;
$('example').onclick=()=>{clearForm();if($('kind').value==='python'){$('name').value='CSV report';$('prompt').value='Write a Python CLI that reads a UTF-8 CSV with category and amount columns, totals each category using Decimal and prints sorted JSON with two decimal places. Reject malformed amounts. Add unittest cases for empty input, duplicates, refunds and invalid values.';return}$('game').checked=true;$('name').value='Orbit runner';$('prompt').value='Build a playable neon arcade game. Move a small spaceship with arrow keys to dodge falling asteroids. Draw all graphics on canvas. Show a score, start instructions, collision detection, game over and restart with Space. Fit a 960x600 viewport. Use Polish UI labels.'};
const votes=()=>[...$('votes').querySelectorAll('input')];
$('allVotes').onclick=()=>votes().forEach(x=>x.checked=true);
$('noVotes').onclick=()=>votes().forEach(x=>x.checked=false);
$('multi').onchange=()=>$('panelBox').hidden=!$('multi').checked;
function recoveryView(){
 const off=!$('diagnostician').value||$('audit').checked;
 $('restarts').disabled=off;
 if(off)$('restarts').value=0;
 const n=Number($('restarts').value);
 $('retryHelp').textContent=off?'Off · no automatic restarts':n?'Up to '+(1+n)+' builds with separate time and repair limits. Models may change.':'Analysis only · no restart'
}
$('diagnostician').onchange=recoveryView;
$('restarts').oninput=recoveryView;
function teamView(){
 recoveryView();
 $('team').hidden=!$('manager').value||$('audit').checked;
 $('manager').disabled=$('audit').checked;
 if($('thinking_manager'))$('thinking_manager').disabled=$('audit').checked||$('thinking_manager').dataset.supported!=='yes';
}
$('manager').onchange=teamView;
$('audit').onchange=teamView;
function lockView(){
 $('lockHelp').textContent=$('lockHtml').checked?'After initial creation, edit only app.js and style.css. Keep game text and graphics on canvas. Preserve existing features.':'HTML body and title edits allowed. Document wrapper and scripts remain protected.';
}
$('lockHtml').onchange=lockView;
let restorePending=null,modelsReady=false;
const roleDefaults={manager:'on',model:'off',alternate:'off',third:'off',reviewer:'on',diagnostician:'on'};
const modeCache=new Map(),modeWanted={...roleDefaults},modeRevision={};
function pairThinking(id){
 const actor=$(id),label=document.querySelector('label[for="'+id+'"]');
 const row=document.createElement('div');row.className='modelPair';
 actor.before(row);
 const left=add(row,'div',''),right=add(row,'div','');
 if(label)left.append(label);
 left.append(actor);
 return right
}
async function syncThinking(id){
 const actor=$(id).value,target=$('thinking_'+id),box=target.parentNode;
 const revision=modeRevision[id]=(modeRevision[id]||0)+1;
 target.disabled=true;
 target.replaceChildren(new Option('OFF','off'));
 target.dataset.supported='no';
 if(!actor)return;
 if(!modeCache.has(actor))modeCache.set(actor,request('/developer/thinking?model='+encodeURIComponent(actor)));
 let list;
 try{list=(await modeCache.get(actor)).values}
 catch(e){modeCache.delete(actor);if(modeRevision[id]===revision)error(e);return}
 if(modeRevision[id]!==revision||actor!==$(id).value||!list.length)return;
 const wanted=modeWanted[id]||roleDefaults[id];
 target.replaceChildren();
 for(const x of ['auto',...list])target.add(new Option(x==='auto'?'Auto':x.toUpperCase(),x));
 target.value=wanted==='auto'||list.includes(wanted)?wanted:['off','low'].includes(wanted)?list[0]:list[list.length-1];
 modeWanted[id]=target.value;
 target.disabled=$(id).disabled;
 target.dataset.supported='yes'
}
for(const id of Object.keys(roleDefaults)){
 const box=pairThinking(id);
 const label=add(box,'label','Thinking'),target=add(box,'select','');
 target.id=label.htmlFor='thinking_'+id;
 target.disabled=true;target.add(new Option('OFF','off'));
 target.onchange=()=>{modeWanted[id]=target.value};
 $(id).addEventListener('change',()=>syncThinking(id))
}
function restoreThinking(r){
 for(const id of Object.keys(roleDefaults)){
  modeWanted[id]=r.thinking?.[id]||roleDefaults[id];
  syncThinking(id)
 }
}
function restore(r){
 restorePending=r;
 $('lockHtml').checked=r.lock_html!==false;
 $('teamRules').value=r.team_rules||'';
 lockView();
 for(const id of ['model','manager','alternate','third','reviewer','diagnostician']){
   if([...$(id).options].some(opt=>opt.value===(r[id]||'')))$(id).value=r[id]||'';
 }
 for(const id of ['minutes','repairs'])if(r[id]!=null)$(id).value=r[id];
 $('restarts').value=r.restarts||0;
 $('verbose').checked=!!r.verbose;
 $('skipBlocked').checked=r.skip_blocked!==false;
 $('multi').checked=!!r.panel?.length;$('multi').onchange();
 votes().forEach(x=>x.checked=(r.panel||[]).includes(x.value));
 teamView();restoreThinking(r);if(modelsReady)restorePending=null
}
function readBrief(){
 const panel=!$('team').hidden&&$('multi').checked?votes().filter(x=>x.checked&&x.value!==$('reviewer').value).map(x=>x.value):[];
 let b={thinking:{...modeWanted},operation,panel,diagnostician:$('diagnostician').value,restarts:Number($('restarts').value),skip_blocked:$('skipBlocked').checked,third:$('team').hidden?'':$('third').value,lock_html:$('lockHtml').checked,team_rules:$('teamRules').value,manager:$('audit').checked?'':$('manager').value,alternate:$('team').hidden?'':$('alternate').value,kind:$('kind').value,verbose:$('verbose').checked,parent:parentId,lives:$('lives').checked,game:$('game').checked||$('lives').checked,audit:$('audit').checked};for(const id of ['name','model','prompt','repairs','minutes','reviewer'])b[id]=$(id).value;return b
}
async function importBase(){
 const b=readBrief(),u=Object.fromEntries([...$('importFiles').files].map(f=>[f.name,f]));
 if(!b.name.trim()||b.prompt.trim().length<3)throw Error('Enter project name and goal');
 const names=b.kind==='python'?{main:'main.py',tests:'test_main.py'}:{body:'index.html',css:'style.css',js:'app.js'};
 if($('importFiles').files.length!==Object.keys(names).length)throw Error('Select exactly '+Object.values(names).join(', '));
 const source={};for(const [field,file] of Object.entries(names)){if(!u[file]||u[file].size>100000)throw Error('Missing or too large: '+file);source[field]=await u[file].text()}
 operation='revise';b.operation='revise';b.audit=false;key=(await request('/projects/import',{b,source})).id;parentId=key;last='';$('importFiles').value='';$('parent').textContent='Using imported version '+key.slice(0,8);$('title').textContent='New revision';$('submit').textContent='Continue build';$('error').textContent='';refresh()
}
$('importBtn').onclick=async()=>{try{$('submit').disabled=$('importBtn').disabled=true;await importBase()}catch(e){error(e)}finally{$('submit').disabled=$('importBtn').disabled=false}};
$('form').onsubmit=async e=>{e.preventDefault();$('submit').disabled=$('importBtn').disabled=true;
try{if($('importFiles').files.length)await importBase();let b=readBrief();if(b.audit&&(!parentId||!b.reviewer))throw Error('Choose a project version and reviewer first');
key=(await request('/projects',b)).id;last='';$('error').textContent='';clearForm();refresh()}catch(e){error(e)}finally{$('submit').disabled=$('importBtn').disabled=false}};
let renderedId='',renderedText='';
function show(t){
 const {server_now,...stable}=t;
 if(server_now){clockBase=server_now;clockMark=performance.now()}
 const sig=JSON.stringify(stable);
 if(renderedId===t.id&&sig===renderedText)return;
 const keep=new Map(),entries=()=>[...$('out').querySelectorAll('details')];
 const name=d=>d.querySelector('summary')?.textContent;
 if(renderedId===t.id)for(const d of entries())keep.set(name(d),[d.open,d.querySelector('pre')?.scrollTop||0]);
 renderBuild(t);
 renderedId=t.id;renderedText=sig;
 for(const d of entries()){
  const prev=keep.get(name(d));if(!prev)continue;
  d.open=prev[0];const pre=d.querySelector('pre');if(pre)pre.scrollTop=prev[1]
 }
}
let clockBase=0,clockMark=0;
function tickActivity(){
 const now=clockBase?clockBase+(performance.now()-clockMark)/1000:Date.now()/1000;
 for(const el of document.querySelectorAll('#out [data-since]')){
  const sec=Math.max(0,Math.floor(now-Number(el.dataset.since)));
  el.textContent=[Math.floor(sec/3600),Math.floor(sec/60)%60,sec%60].map(n=>String(n).padStart(2,'0')).join(':')
 }
 const badge=$('activityBadge');
 if(badge&&clockBase)badge.textContent=performance.now()-clockMark>12000?'Last known activity · connection delayed':'● Live'
}
setInterval(tickActivity,1000);
function renderBuild(t){
const r=t.result||{},o=$('out');o.replaceChildren();
const h=add(o,'div','','row');add(h,'h2',r.name||'Build');add(h,'b',t.status==='done'?(r.passed?'Checks passed':r.issues?.length?'Issues found':'Saved'):t.status,t.status==='done'&&!r.passed?'queued':t.status);
const allReviews=r.reviews||[],counts=add(o,'div','','counts');
function counter(title,list){
 const box=add(counts,'span',title),bad=list.filter(x=>x.defects?.some(y=>y.trim())).length;
 add(box,'b','✓ '+(list.length-bad),'done').title='No blocking defects';
 add(box,'b','✕ '+bad,'failed').title='Blocking defects'
}
if(r.review_step)counter('Step '+r.review_step,allReviews.filter(x=>x.step===r.review_step));
counter('Build reviews',allReviews);
if(r.retry_of)add(o,'small','Automatic restart · '+r.restarts+' remaining');
add(o,'small','Build ID · '+t.id);
if(r.retry_of)add(o,'button','Previous attempt · '+r.retry_of.slice(0,8)).onclick=()=>{key=r.retry_of;last='';refresh()};
if(r.restart_id){
 const jump=add(o,'section','','queue');
 add(jump,'b','This attempt has ended');
 add(jump,'p','A separate build was queued. The export above covers this attempt only.');
 add(jump,'button','Open automatic restart · '+r.restart_id.slice(0,8),'primary').onclick=()=>{key=r.restart_id;last='';refresh()};
}
if(r.final_review){
 const f=r.final_review,box=add(o,'section','','queue');
 add(box,'b','Final review · '+f.status+' · '+r.diagnostician);
 if(f.message)add(box,'p',f.message);
 if(f.opinion?.decision==='reopen'){
  add(box,'p','Step '+f.opinion.step+' · '+f.opinion.reason);
  add(box,'small',f.opinion.file+' · '+f.opinion.quote);
  if(f.status!=='duplicate'){
   add(box,'p','Reopen votes · '+f.yes+' / '+f.total+' · required '+f.threshold);
   const v=add(box,'details','');add(v,'summary','Council votes');
   add(v,'p','Final reviewer · '+r.diagnostician+' · reopen × 2');
   for(const a of f.votes){
    add(v,'b',a.role+' · '+a.model+' · '+a.decision);
    add(v,'p',a.reason);
    if(a.quote)add(v,'small',a.file+' · '+a.quote);
   }
  }
 }
}
if(r.diagnosis){
 const diag=add(o,'section','','queue');
 add(diag,'b','Failure analysis · '+r.diagnostician);
 add(diag,'p',r.diagnosis.cause);add(diag,'p',r.diagnosis.advice);
 if(r.restart_id){
  const n=r.next_team;
  add(diag,'small','Developer · '+n.model+' | Sztygar · '+(n.manager||'Off')+' | Review · '+(n.reviewer||'Off'));

 }
}
const liveAction=t.status==='running'&&!!r.activity;
if(r.activity){
 const a=r.activity,box=add(o,'section','','activity'),head=add(box,'div','','row');
 add(head,'b',a.role+' · '+a.actor+(a.thinking?' · Thinking '+a.thinking.toUpperCase():''));
 if(liveAction)add(head,'small','● Live').id='activityBadge';
 else add(head,'small','Last activity · '+t.status);
 add(box,'p',a.label.replace('Manager · ','').replace(' · '+a.actor,''));
 if(a.stage)add(box,'small','Step '+a.stage.number+'/'+a.stage.total+' · '+a.stage.task);
 if(liveAction){
 const clocks=add(box,'div','','clocks');
 for(const [title,start] of [['Current action',a.since],['Step',a.stage?.since],['Build · '+r.minutes+' min budget',r.started]]){
  if(!start)continue;
  const col=add(clocks,'div','');add(col,'small',title);add(col,'strong','00:00:00').dataset.since=start
 }
 tickActivity()
 }
}else{
 const box=add(o,'section','','activity');
 add(box,'b',t.status==='running'?'Waiting for model update':'Last log · '+t.status);
 add(box,'p',r.log?.at(-1)||'No activity reported');
 if(r.model)add(box,'small','Configured developer · '+r.model)
}
add(h,'a','Export log · '+t.id.slice(0,8)).href='/projects/'+t.id+'/log';
const inheritedQueue=!!r.parent&&!!r.tickets?.length&&!r.review_step&&!r.events?.some(e=>e.event==='plan');
if((r.manager||r.manager_latest)&&!r.audit){
 const m=r.manager_latest,a=r.activity,card=add(o,'section','','boss');
 add(card,'b','Sztygar · '+(r.manager||''));
 if(t.status==='running'){
  let status='Waiting for worker';
  if(a){
   status=a.role==='Sztygar'?a.label.replace('Manager · ',''):a.role==='Diagnostician'?'Failure analysis in progress':'Waiting for '+a.actor+' · '+a.label.replace(' · '+a.actor,'');
   if(a.label.startsWith('Preflight review')&&r.panel?.length)status+=' · '+(r.panel_reports?.length||0)+' reports received';
  }
  add(card,'p',status);
 }
 if(m){
  add(card,'small',['Last decision',m.action.toUpperCase(),m.writer,m.task].filter(Boolean).join(' · '));
  add(card,'p',m.reason)
 }else add(card,'small','No decision in this run yet')
}
if(r.panel_reports?.length){
 const d=add(o,'details','');add(d,'summary','Independent reviews');
 for(const report of r.panel_reports){
  add(d,'b',report.model);
  for(const x of report.items)add(d,'p',x.number+' · '+x.status+' · '+x.reason+' '+(x.proposal||''))
 }
 if(r.selection)add(d,'small','Selected · '+r.selection.models.map((m,i)=>(i+1)+' '+m).join(' · '))
}
if(r.failed_history?.length){
 const d=add(o,'details','');add(d,'summary','Failed attempts');
 for(const f of r.failed_history){add(d,'p',f.model+' · '+f.task+' · '+f.reason);if(f.change)add(d,'pre',f.change)}
}
if(r.inspection){
 const d=add(o,'details','');d.open=true;
 add(d,'summary','Preflight · '+(r.selection?'panel':r.reviewer));
 for(const x of r.inspection.items)add(d,'p',x.number+' · '+x.status+' · '+x.task+' · '+x.reason);
 if(r.inspection.preserve.length)add(d,'small','Preserve · '+r.inspection.preserve.join(' · '));
 if(r.unchanged)add(d,'b','Already implemented · files unchanged')
}
if(r.manager&&!r.audit&&!r.unchanged){
 const board=add(o,'section','','queue'),items=r.tickets||[],count=items.filter(x=>x.status==='done').length;
 add(board,'b',inheritedQueue?'Previous run · saved queue':'Current queue');
 add(board,'small',items.length?count+' / '+items.length+(inheritedQueue?' accepted previously':' accepted in this run'):'Waiting for plan');
 if(items.length){const meter=add(board,'progress','');meter.max=items.length;meter.value=count}
 for(const [i,x] of items.entries()){
  const line=add(board,'div','','ticket');line.dataset.state=x.status;
  const label=x.status==='active'&&['paused','failed'].includes(t.status)?'unfinished':x.status;
  add(line,'b',(i+1)+' · '+label+' · '+x.owner+' · '+x.tries+(x.tries===1?' attempt':' attempts'));
  add(line,'span',x.task);add(line,'small','Check: '+x.check);
  if(x.note)add(line,'span',x.note)
 }
 if(r.memory?.length){const history=add(board,'details','');add(history,'summary','Project memory · last '+r.memory.length);
 for(const entry of r.memory)add(history,'small',entry.owner+' · '+entry.task)}
}
if(r.test_output){const d=add(o,'details','');d.open=true;add(d,'summary','Python unittest');add(d,'pre',r.test_output)}
if(r.events){const d=add(o,'details','');add(d,'summary','Execution log');add(d,'pre',r.events.map(v=>v.seconds+' s · '+v.event+' '+(v.action||'')+' '+(v.strategy||v.reason||v.model||'')).join('\n'))}
if(r.draft&&t.status==='failed'){const d=add(o,'details','');add(d,'summary','Rejected draft · inspect only');for(const [file,code] of Object.entries(r.draft)){add(d,'b',file);add(d,'pre',code)}}
if(r.prompt)add(o,'p',r.prompt);
if(r.checked_candidate&&['failed','paused'].includes(t.status))add(o,'a','Download candidate ZIP (unapproved)').href='/projects/'+t.id+'/candidate.zip';
if(r.kind==='web'&&typeof r.lock_html==='boolean')add(o,'small',r.lock_html?'HTML lock · ON':'HTML lock · OFF');
if(r.team_rules){const d=add(o,'details','');add(d,'summary','Shared instructions');add(d,'p',r.team_rules)}
if(r.plan){const d=add(o,'details','');add(d,'summary','Implementation plan');add(d,'p',r.plan)}
for(const line of r.log||[])add(o,'div','› '+line);
if(r.minutes&&t.status!=='running')add(o,'small',(r.seconds||0)+' s · '+r.minutes+' min budget · '+r.repairs+' repairs allowed');
for(const v of r.reviews||[]){const d=add(o,'details','');d.open=true;add(d,'summary','Code review '+v.round+' · '+r.reviewer);add(d,'p',v.summary);for(const e of v.defects)add(d,'p',e,'failed')}
if(r.retained)add(o,'p','Previous files retained. Download and Continue use the parent version.','queued');
if(r.diff){const d=add(o,'details','');add(d,'summary','View changes');add(d,'pre',r.diff)}
if(t.error)add(o,'p',t.error,'failed');
if(t.status==='running'&&!t.error)add(o,'button','Pause after stage').onclick=async()=>{try{await request('/projects/'+t.id+'/pause',{})}catch(e){error(e)}refresh()};
if(r.image){add(o,'small','Chromium screenshot · 960 × 600');const im=add(o,'img','');im.alt='Project preview';im.src='data:image/jpeg;base64,'+r.image}
if(r.after){add(o,'small','After Space and ArrowRight');add(o,'img','').src='data:image/jpeg;base64,'+r.after}
if(['failed','paused'].includes(t.status)&&r.prompt&&!r.files)add(o,'button','Retry brief').onclick=()=>{clearForm();$('kind').value=r.kind||'web';kindChanged();$('game').checked=!!r.game;$('lives').checked=!!r.lives;$('prompt').value=r.prompt;$('name').value=r.name;parentId=r.parent||'';if(parentId)operation='revise';if(parentId)$('parent').textContent='Based on '+parentId.slice(0,8);if([...$('model').options].some(opt=>opt.value===r.model))$('model').value=r.model;restore(r);$('prompt').focus()};
if(!r.files||['running','queued'].includes(t.status))return;
if(r.kind!=='python')add(o,'small','Smoke test checks startup, page errors and key presses. Verify gameplay and inspect the code before running it locally.');
const bar=add(o,'div','','row');add(bar,'a','Download ZIP','primary').href='/projects/'+t.id+'/zip';
function prepare(mode){
 operation=mode==='Continue'?'resume':mode==='Reset plan'?'replan':'revise';
 $('importFiles').value='';$('kind').value=r.kind||'web';kindChanged();parentId=t.id;$('title').textContent=mode;$('name').value=r.name;
 $('parent').textContent='Based on '+r.name+' · '+t.id.slice(0,8);
 $('lives').checked=!!r.lives;
 $('game').checked=r.game??/asteroid|asteroidy|arcade|canvas game/i.test(r.prompt);
 $('audit').checked=mode==='Review only';
 restore(r);
 if($('audit').checked&&!$('reviewer').value)$('reviewer').value=$('model').value;
 $('prompt').value=mode==='Revise project'?'':r.prompt;
 $('submit').textContent=$('audit').checked?'Run review':'Continue build';
 if(operation==='resume'){
  $('parent').textContent+=' · Continue from step '+((r.completed||[]).length+1)+' · Plan locked. Add guidance in Shared instructions.';
  $('submit').textContent='Continue saved plan'
 }else if(operation==='replan')$('submit').textContent='Create new plan';
 else if(mode==='Revise project')$('submit').textContent='Build revision';
 $('prompt').focus()
}
if(r.remaining?.length&&!r.passed)add(bar,'button','Continue').onclick=()=>prepare('Continue');
for(const mode of ['Revise project','Reset plan','Review only'])add(bar,'button',mode).onclick=()=>prepare(mode);
const done=r.completed||[],todo=r.remaining||[],stages=r.stages||[];
if(done.length||todo.length){
 const panel=add(o,'section','','queue');
 add(panel,'b','Stage history · '+done.length+' / '+(done.length+todo.length)+' accepted');
 add(panel,'small','Restore creates a separate version. Choose Continue there to run the next step.');
 function button(el,n){
  const btn=add(el,'button',n?'Restore after '+n:'Restore starting files');
  btn.onclick=async()=>{btn.disabled=true;try{
   key=(await request('/projects/'+t.id+'/restore/'+n,{})).id;
   clearForm();last='';await refresh()
  }catch(e){error(e)}finally{btn.disabled=false}}
 }
 if(stages.includes(0))button(panel,0);
 [...done,...todo].forEach((task,i)=>{
  const line=add(panel,'div','','ticket');
  line.dataset.state=i<done.length?'done':i===done.length?'active':'queued';
  add(line,'b',(i+1)+' · '+(i<done.length?'Accepted':r.tickets?.some(x=>x.task===task&&x.status==='blocked')?'Blocked':i===done.length?'Next':'Queued'));
  add(line,'span',task);
  if(stages.includes(i+1))button(line,i+1)
 })
 if(!stages.length)add(panel,'small','Legacy version · only the latest saved files are available.')
}
if(r.parent)add(o,'button','Open parent version').onclick=()=>{key=r.parent;last='';refresh()};
for(const [file,code] of Object.entries(r.files)){const d=add(o,'details','');add(d,'summary',file);add(d,'pre',code)}
}
let removing=false;
const finishedBuild=r=>['done','paused','failed'].includes(r.status);
function removalButton(el,rows,all){
 const btn=add(el,'button',all?'Delete all projects':'Delete project','removeProject');
 btn.type='button';
 btn.disabled=!rows.length||rows.some(r=>!finishedBuild(r));
 if(btn.disabled)btn.title='Wait for queued or active builds to finish, or pause them first.';
 btn.onclick=async()=>{
  if(removing)return;
  const ids=rows.map(r=>r.id),root=all?'*':rows[0].root;
  const target=all?'ALL '+new Set(rows.map(r=>r.root)).size+' projects':rows[0].name+' ('+root.slice(0,8)+')';
  const warning='Permanently delete '+target+'?\n\n'+ids.length+' versions including files, reviews, checkpoints and logs will be lost. This cannot be undone.';
  const confirmation=all?'DELETE ALL':'DELETE PROJECT';
  if(all?prompt(warning+'\n\nType DELETE ALL to confirm.')!==confirmation:!confirm(warning))return;
  removing=true;btn.disabled=true;
  try{
   const result=await request('/projects/delete',{root,ids,confirmation});
   if(ids.includes(parentId))clearForm();
   if(ids.includes(key)){
    key=last=renderedId=renderedText='';
    $('out').replaceChildren();add($('out'),'h2','Build preview');add($('out'),'p','Select a project or start a new one.');
   }
   $('jobs').dataset.sig='';
   $('removeNotice').textContent='Deleted '+result.projects+' project(s), '+result.deleted+' version(s).';
  }catch(e){$('removeNotice').textContent=e.message}
  finally{removing=false;btn.disabled=false;refresh()}
 }
}
async function refresh(){if(busy||removing)return;busy=true;try{
const rows=await request('/projects');if(!key&&rows.length)key=rows[0].id;
if(removing)return;
const signature=JSON.stringify(rows)+key;
if($('jobs').dataset.sig!==signature){
$('jobs').dataset.sig=signature;$('jobs').replaceChildren();const groups=new Map();
for(const row of rows){if(!groups.has(row.root))groups.set(row.root,[]);groups.get(row.root).push(row)}
for(const group of groups.values()){
 const d=add($('jobs'),'details','');d.open=group.some(x=>x.id===key);add(d,'summary',group[0].name+' ('+group.length+')');
 for(const [i,row] of group.entries()){let b=add(d,'button','v'+(group.length-i)+' · '+(row.audit?'Review':'Build')+' · '+row.id.slice(0,8),row.id===key?'selected':'');add(b,'small',row.status+' · '+new Date(row.created*1000).toLocaleString(),row.status);b.onclick=()=>{key=row.id;last='';refresh()}}
 removalButton(d,group,false)
}
$('removeAll').replaceChildren();if(rows.length)removalButton($('removeAll'),rows,true);
}
if(key&&last!==key){const t=await request('/tasks/'+key);if(!removing&&t.id===key){show(t);if(['failed','paused','done'].includes(t.status))last=key}}
}catch(e){error(e)}finally{busy=false}}
request('/chat/models').then(v=>{for(const m of v.models){const l=add($('votes'),'label',''),c=add(l,'input','');c.type='checkbox';c.value=m;l.append(document.createTextNode(' '+m));for(const id of ['model','reviewer','manager','alternate','third','diagnostician'])$(id).add(new Option(m,m))}if(v.models.includes('qwen3:8b'))$('model').value='qwen3:8b';modelsReady=true;if(restorePending)restore(restorePending);else for(const id of Object.keys(roleDefaults))syncThinking(id)}).catch(error);
refresh();setInterval(refresh,3000)
</script></html>"""
