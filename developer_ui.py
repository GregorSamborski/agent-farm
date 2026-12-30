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
[hidden]{display:none!important}
body{max-width:1800px;padding-inline:clamp(16px,2.5vw,44px)}
main{grid-template-columns:minmax(320px,26%) minmax(0,1fr) minmax(302px,23%);align-items:start}
main>*{min-width:0}
#buildSide{position:sticky;top:14px;max-height:calc(100dvh - 28px);overflow:auto;scrollbar-width:thin;overflow-wrap:anywhere;scrollbar-color:#45636a transparent}
.sideHead{padding:0 3px 14px}
.sideHead small{margin:4px 0 0;font:13px monospace}
#buildSide details,#sideEmpty{background:#192329;border:1px solid #304047;border-radius:14px;margin:0 0 12px}
#sideEmpty{padding:16px}
#buildSide summary{font-weight:650;color:#edf6f6;padding:14px 16px}
#buildSide summary::marker{color:#86edbe}
#sideCount{float:right;color:#86edbe;background:#203d39;font-size:13px;border-radius:10px;padding:1px 9px}
.agentRow{padding:13px 16px;border-top:1px solid #304047;font-size:14px}
.agentRow small{margin:2px 0 6px;font-size:12px}
.actionLine{color:#cfdee3;font-size:13px}
.agentRow.isLive{background:#102923;box-shadow:inset 3px 0 #86edbe}
.isLive .actionLine{color:#86edbe}
.setting{display:flex;justify-content:space-between;gap:12px;padding:8px 16px;font-size:13px;border-top:1px solid #304047;color:#abc0c8}
.setting b{color:#edf6f6;text-align:right;font-weight:550;min-width:0}
#sidePrompt,#sideRules{margin:0;padding:0 16px 15px;white-space:pre-wrap;font-size:14px}
@media(max-width:1150px) and (min-width:761px){
 main{grid-template-columns:minmax(300px,36%) minmax(0,1fr);grid-template-rows:auto 1fr}
 main>div:first-child{grid-row:1/3}
 #buildSide{grid-column:2;grid-row:1;position:static;max-height:none}
 #out{grid-column:2;grid-row:2}
}
@media(max-width:760px){#buildSide{position:static;max-height:none;width:100%;order:1}main>div:first-child{width:100%}#out{order:2}article,form{padding:15px}}
.grid14{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:15px 0}.lane14,.card14{padding:10px;border-radius:10px;background:#101b22;overflow-wrap:anywhere}.card14{background:#1d3039;margin:8px 0}.card14 summary{font-size:14px}.card14 button,#draftBoard button{padding:6px 9px}.card14 label{margin:6px 0}@media(max-width:850px){.grid14{grid-template-columns:1fr}}
#follow>div{padding:0 15px 15px}#follow textarea{min-height:92px}#follow button{padding:7px 10px}#followCount{color:#86edbe;font-size:13px}.followItem{border-top:1px solid #37484e;padding-top:12px;margin-top:12px}.followItem p{margin:8px 0}#followMessage{color:#ffd490}
</style>
<div class="row"><h1>Developer</h1><a href="/workspace">Workspaces</a><span>Web · Python CLI</span></div>
<div id="error" role="alert"></div>
<main><div><form id="form"><div class="row"><h2 id="title">New project</h2><button type="button" id="example">Example</button></div>
<label for="workspace">Source</label><select id="workspace"><option value="">Standard Developer project</option></select>
<small hidden id="wsHint">Local branch work · commit manual edits first. Each accepted step creates a commit. Use numbered steps to control order. Text projects only. No dependency installation or panel voting. Review changes in Workspaces.</small>
<label for="kind">Project type</label><select id="kind"><option value="web">Web · HTML / CSS / JS</option><option value="python">Python CLI · unittest</option></select>
<label for="name">Project name</label><input id="name" maxlength="80" required placeholder="Orbit runner">
<label for="prompt">Brief or requested changes</label><textarea id="prompt" maxlength="2500" minlength="3" required placeholder="Describe the interface, controls and expected behaviour."></textarea>
<details id="draftBoard" hidden><summary>Workspace backlog</summary>
<small>Optional. Add up to 12 ordered cards to replace automatic planning. TEST, REVIEW and DIAGNOSE are read-only. The brief remains the overall goal.</small>
<div id="draftCards"></div><button id="newCard" type="button">+ Card</button>
<small>Drafts store the brief and cards in this browser only. Avoid secrets.</small>
<button type="button" id="saveBoard">Save draft</button> <button type="button" id="loadBoard">Load</button> <button type="button" id="forgetBoard">Delete draft</button><small id="boardMsg"></small></details>
<div id="project-manager">
<label for="manager">Foreman (Sztygar) · Project Manager</label><select id="manager"><option value="">Off · standard planning</option></select>
<label for="manager_backup">Workspace foreman backup</label><select id="manager_backup"><option value="">Auto · local team</option></select>
<small>On external provider failure the local backup takes over during cooldown. Auto prefers the reviewer, then the diagnostician, then other local team members.</small>
<small>The foreman assigns tasks and checks each result. A numbered list of 2 to 6 lines fixes the order. The manager never edits files.</small>
</div>
<div id="chains"></div>
<label><input type="checkbox" id="zeroBudget"> Zero Budget · 0 paid tokens</label><small id="budgetHidden" role="status" style="color:#ffcc87"></small>
<small>Local Ollama and OpenRouter Free only. Electricity and hardware still cost money. Free routes can stop at quota.</small>
<label for="model">Developer model</label><select required id="model"></select>
<div id="team" hidden><label for="alternate">Second developer</label><select id="alternate"><option value="">Off · one developer</option></select>
<label for="third">Third developer</label><select id="third"><option value="">Off</option></select>
<label><input id="skipBlocked" type="checkbox" checked> Continue with independent tasks after three developers fail</label>
<label><input id="multi" type="checkbox"> Multi-model review</label>
<div id="panelBox" hidden><small>Existing projects only. Main reviewer plus selected models, one at a time. Uses the build time budget.</small>
<button type="button" id="allVotes">Select all</button> <button type="button" id="noVotes">Clear choices</button><div id="votes"></div></div>
</div>
<div id="specialists" hidden>
<label for="experiment">A/B experiments</label>
<select id="experiment"><option value="off">Off</option><option value="rescue">Rescue after 3 rejections or a repair loop</option><option value="first">Compare from first edit</option></select>
<label><input id="parallelEdits" type="checkbox" disabled> Generate both edits concurrently</label>
<small>One comparison per stage. Two temporary branches, same source excerpts. Parallel requests can increase memory use and may queue in Ollama. Browser checks run sequentially.</small>
<label for="profile">Execution profile</label>
<select id="profile"><option value="fast">Fast</option><option value="balanced" selected>Balanced</option><option value="quality">Quality</option></select>
<small id="profileInfo"></small>
<label><input id="preferLoaded" type="checkbox" checked> Prefer developers loaded on GPU</label>
<small>Requires automatic ranking. Explicit handoffs take priority.</small>
<label for="architect">Architect</label><select id="architect"><option value="">Off</option></select>
<small>One read-only design pass before planning. Uses source excerpts.</small>
<label for="qa_model">QA engineer</label><select id="qa_model"><option value="">Off</option></select>
<small>Plans and repairs browser tests. Enable Automatic QA for scenarios and failure rechecks.</small>
</div>
<label for="reviewer">Code reviewer</label><select id="reviewer"><option value="">Off</option></select>
<label for="diagnostician">Final reviewer + failure analyst · thinking when supported</label>
<select id="diagnostician"><option value="">Off</option></select>
<label for="restarts">Automatic restarts (0-10, shared with final review)</label>
<input id="restarts" type="number" min="0" max="10" value="0" required disabled>
<small id="retryHelp">Off · no automatic restarts</small>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px"><div><label for="minutes">Minutes (1-240)</label><input id="minutes" type="number" min="1" max="240" required value="15"></div>
<div><label for="repairs">Repairs (0-50)</label><input id="repairs" type="number" min="0" max="50" required value="3"></div></div>
<details id="recoverySettings" hidden><summary>Workspace · diagnostics and limits</summary>
<label><input type="checkbox" id="autonomy" checked style="width:auto"> Autonomous diagnosis</label>
<label><input type="checkbox" id="delegation" checked style="width:auto"> Agent delegation</label>
<small>Requires autonomous diagnosis. Up to two handoff decisions and one manager ruling per incident.</small>
<small>Uses extra model calls after failures. Select a different Final reviewer for independent diagnosis. Diagnostics may contain code.</small>
<label>Output tokens per model call<select id="outputTokens"><option value="0">Auto · role defaults</option><option>4096</option><option>6144</option><option>8192</option><option>12288</option><option>16384</option></select></label>
<label>Maximum context tokens<select id="contextTokens"><option>8192</option><option selected>16384</option><option>32768</option><option>65536</option><option value="131072">131072 (128K, experimental)</option></select></label>
<small>Local Workspace roles can use smaller contexts. Manual output capped at half the context. 128K increases memory demand. Output remains capped at 16384.</small>
<label><input id="adaptive" type="checkbox" checked> Adaptive budgets</label>
<small>Short tool calls, focused stages and one bounded output retry. Output is a ceiling.</small>
<label><input type="checkbox" id="autoSplit" checked> Split oversized stages</label>
<label><input type="checkbox" id="evidenceReview" checked> Verify review citations and QA coverage</label>
<small>Up to two split requests per build. Explicit cards and ordered lists stay intact.</small>
<label><input type="checkbox" id="specialize" checked> Track role performance and developer specialties</label>
<small>Developer scores use archived workspace attempts. Role summaries use up to 50 prior runs. Automatic ranking selects the developer.</small>
<label><input id="smartRoute" type="checkbox" checked> Rank developers automatically</label>
<label><input id="explore" type="checkbox" checked> Explore alternative developers</label>
<small>First assignment only · 80% ranked, 15% least tried, 5% random. Explicit handoffs keep priority.</small>
<small>Uses up to 50 recent runs. Reduced first-pass thinking except in Quality. Explicit handoffs to unused developers take priority.</small>
<label>Developer tool rounds per attempt (0-5)<input type="number" id="toolRounds" min="0" max="5" value="0"></label>
<small>Extra model calls for search, symbol lookup, file reads and saved Chromium tests. Zero disables tools.</small>
<label><input type="checkbox" id="selfReview"> Developer self-review before handoff</label>
<label>Ollama timeout per request (seconds)<input id="modelTimeout" type="number" min="30" max="3600" value="600"></label></details>
<small>Each step gets one attempt. Repairs are shared across steps. Time is checked between stages.</small>
<label><input style="width:auto" id="verbose" type="checkbox"> Include patch excerpts in logs</label><small>Logs are shared on the LAN. Do not include secrets.</small>
<label for="teamRules">Shared instructions · all agents</label>
<textarea id="teamRules" rows="3" maxlength="1200" style="min-height:75px;height:85px" placeholder="Optional rules for this project and its revisions"></textarea>
<div id="webOptions">
<label><input id="lockHtml" type="checkbox" checked style="width:auto"> Lock index.html</label>
<small id="lockHelp">After initial creation, edit only app.js and style.css. Keep game text and graphics on canvas. Preserve existing features.</small>
<label><input style="width:auto" id="automaticQA" type="checkbox" checked> Automatic QA</label>
<small>Run browser scenarios on the final step. Failed checks can save screenshots in the build log. Web workspaces save tests.json and TESTS.md. Disable for non-web workspaces.</small>
<label><input style="width:auto" id="visualQA" type="checkbox" checked> Visual QA · web workspaces</label>
<label for="vision_model">Vision observer (local)</label><select id="vision_model"><option value="">Auto · assigned local vision models</option></select>
<small>Only the Vision observer sees screenshots. Reviewers receive text findings and frame/action references. Select a local vision model independently of Developer and QA. Frames stay local.</small>
</div><label><input style="width:auto" id="audit" type="checkbox"> Review only · keep source unchanged</label>
<details><summary>Import files</summary><small>Web: index.html, style.css and app.js. Python: main.py and test_main.py. Build imports selected files before editing. Import version only saves them as a base.</small><input type="file" id="importFiles" multiple><button type="button" id="importBtn">Import version</button></details>
<p id="parent"></p><div class="row"><button id="submit" class="primary">Build project ↗</button><button type="button" id="reset">Clear</button></div>
<small>Python runs unittest offline in Pyodide. Standard library only. Progress is saved on the farm. You can close this tab.</small></form>
<article><h2>Projects &amp; versions</h2><small id="removeNotice" role="status"></small><div id="jobs"></div><div id="removeAll"></div></article></div>
<article id="out"><h2>Build preview</h2><p>Choose Example or describe a project. The worker plans it, writes source files and runs checks in Chromium.</p></article>
<aside id="buildSide" aria-label="Selected build">
<div class="sideHead"><h2 id="sideTitle">Build details</h2><small id="sideRef"></small></div>
<details id="follow" hidden><summary>Follow-up queue · <span id="followCount"></span></summary>
<div><div id="followStatus"></div><small id="followHelp"></small>
<label for="followText">Next brief</label><textarea id="followText" maxlength="2500" placeholder="Describe the next change"></textarea>
<label for="followPriority">Priority</label><select id="followPriority"><option value="high">High</option><option value="normal" selected>Normal</option><option value="low">Low</option></select>
<div class="row" style="margin-top:10px"><button class="primary" id="followAdd" disabled>Add to queue</button><button id="followCancel" hidden>Cancel edit</button><button id="followPause" disabled>Pause queue</button></div>
<small role="status" id="followMessage"></small><div id="followRows"></div></div></details>
<p id="sideEmpty">Select a build to see its team and settings.</p>
<div id="sideData" hidden>
<details open id="sideModels"><summary>Model activity <span id="sideCount"></span></summary><div id="modelRows"></div></details>
<details open><summary>Build settings</summary><div id="sideSettings"></div></details>
<details><summary>Brief &amp; instructions</summary><p id="sidePrompt"></p><p id="sideRules"></p></details>
</div></aside></main>
<script>
const foremanLabel='Foreman (Sztygar)';
const roleLabel=role=>['Manager','manager','Sztygar'].includes(role)?foremanLabel:role;

const $=id=>document.getElementById(id);
let operation='auto',key='',parentId='',last='',busy=false;
function add(el,tag,text,cls=''){let x=document.createElement(tag);x.textContent=text;x.className=cls;el.append(x);return x}
async function request(path,data){const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const raw=await r.text();
 let v;
 try{v=JSON.parse(raw)}catch{
  throw Error('HTTP '+r.status+' · '+path.split('?')[0]+' · '+(r.status>=500?'Server failed. Check docker compose logs --tail=80 api':'Expected a JSON response. Check your login and API connection.'))
 }
 if(!r.ok)throw Error(typeof v?.detail==='string'?v.detail:'HTTP '+r.status+' · '+JSON.stringify(v?.detail??'Request failed'));
 return v}
function error(e){$('error').textContent=e.message}
let draftCards=[];
function drawCards(){
 const box=$('draftCards');box.replaceChildren();
 $('newCard').disabled=draftCards.length>=12;
 draftCards.forEach((card,i)=>{
  const row=add(box,'div','','card14'),bar=add(row,'div','','row');
  add(bar,'b','#'+(i+1));
  function button(label,disabled,fn){
   const b=add(bar,'button',label);b.type='button';b.disabled=disabled;b.onclick=()=>{fn();drawCards()}
  }
  button('↑',i===0,()=>draftCards.splice(i-1,0,...draftCards.splice(i,1)));
  button('↓',i===draftCards.length-1,()=>draftCards.splice(i+1,0,...draftCards.splice(i,1)));
  button('Remove',false,()=>draftCards.splice(i,1));
  const select=add(row,'select','');select.setAttribute('aria-label','Stage type');
  for(const k of ['IMPLEMENT','FIX','TEST','REVIEW','DIAGNOSE'])select.add(new Option(k,k));
  select.value=card.kind;select.onchange=()=>card.kind=select.value;
  for(const [field,title] of [['task','Task'],['check','Acceptance criterion']]){
   const label=add(row,'label',title),input=add(label,'input','');
   input.value=card[field];input.maxLength=400;input.required=true;
   input.oninput=()=>card[field]=input.value
  }
 })
}
$('newCard').onclick=()=>{if(draftCards.length<12)draftCards.push({kind:'IMPLEMENT',task:'',check:''});drawCards()};
function draftKey(){return 'agent-farm:board:'+ $('workspace').value}
$('saveBoard').onclick=()=>{
 try{localStorage.setItem(draftKey(),JSON.stringify({cards:draftCards,brief:$('prompt').value}));$('boardMsg').textContent='Saved locally'}
 catch(e){error(e)}
};
$('forgetBoard').onclick=()=>{localStorage.removeItem(draftKey());$('boardMsg').textContent='Local draft deleted'};
$('loadBoard').onclick=()=>{
 try{
  const data=JSON.parse(localStorage.getItem(draftKey()));
  if(!data||!Array.isArray(data.cards)||data.cards.length>12)throw Error('No saved draft for this workspace');
  if((draftCards.length||$('prompt').value)&&!confirm('Replace the current brief and cards?'))return;
  draftCards=data.cards;$('prompt').value=data.brief;drawCards()
 }catch(e){error(e)}
};
function runBoard(o,r,t){
 if(!r.workspace)return;
 const items=r.tickets||[];
 if(items.length){
  const grid=add(o,'div','','grid14');
  for(const [key,title] of [['pending','To do'],['active',['paused','failed'].includes(t.status)?'Stopped':'In progress'],['done','Done']]){
   const col=add(grid,'div','','lane14'),list=items.map((x,i)=>[x,i]).filter(([x])=>(x.status||'pending')===key);
   add(col,'b',title+' · '+list.length,key==='done'?'done':key==='active'?'queued':'');
   for(const [x,i] of list){
    const card=add(col,'details','','card14');
    add(card,'summary','#'+(i+1)+' '+x.task);
    add(card,'small',x.owner+' · '+(x.total_tries??x.tries??0)+' attempts');
    add(card,'p',x.check);
    if(x.commit)add(card,'small','work · '+x.commit.slice(0,10));
    for(const f of x.paths||[])add(card,'small',f)
    if(x.memory_file)add(card,"small","Memory · "+x.memory_file)
   }
  }
 }
 if(r.experiments?.length){
  const area=add(o,'details','','queue');add(area,'summary','A/B experiments · '+r.experiments.length);
  for(const trial of r.experiments){
   add(area,'b','#'+trial.step+' · '+trial.task+(trial.parallel?' · parallel':' · sequential'));
   for(const v of trial.variants){
    const row=add(area,'details','');
    add(row,'summary',v.slot+' · '+v.model+' · '+v.status+(v.seconds!=null?' · '+v.seconds.toFixed(1)+' s':''));
    if(v.paths)add(row,'p',v.paths.join(', ')+' · '+v.changes+' diff characters');
    if(v.browser)add(row,'small','Browser · '+v.passed+' passed · '+v.failed+' failed · '+v.unknown+' unverified');
    if(v.error)add(row,'p',v.error,'failed');
    if(v.diff)add(row,'pre',v.diff)
   }
   add(area,'p',(trial.winner?'Selected '+trial.winner+' · ':'')+trial.reason);
   if(trial.judge)add(area,'small','Compared by '+trial.judge);
   if(trial.accepted_commit)add(area,'small','Accepted on work · '+trial.accepted_commit.slice(0,10))
  }
 }
 if(r.splits?.length){
  const box=add(o,'details','','queue');add(box,'summary','Split stages · '+r.splits.length);
  for(const x of r.splits){add(box,'b',x.original);add(box,'small',x.reason);x.parts.forEach((v,i)=>add(box,'p',(i+1)+'. '+v))}
 }
 if(r.specialize){
  const box=add(o,'details','','queue');add(box,'summary','Model profiles · '+(r.specialty||'Team'));
  add(box,'small','Developer scores use archived outcomes and current attempts. Role summaries include up to 50 prior runs. Role rankings measure schema compliance and speed only. They do not measure correctness.');
  const rows=[...(r.prior_roles||[]),...(r.role_samples||[])];
  const models=new Set([...rows.map(x=>x.model),...(r.dev_board||[]).map(x=>x.model)]);
  const leaders=add(box,'details','');add(leaders,'summary','Response reliability by role');
  for(const role of new Set(rows.map(x=>x.role))){
   const entries=[];
   for(const model of models){
    const group=rows.filter(x=>x.role===role&&x.model===model);
    if(!group.length)continue;
    const total=k=>group.reduce((sum,x)=>sum+x[k],0);
    const calls=total('calls'),valid=total('valid'),seconds=total('ms')/1000/calls;
    entries.push({model,valid,calls,seconds,score:(valid+1)/(calls+2)})
   }
   add(leaders,'b',roleLabel(role));
   for(const x of entries.sort((a,b)=>b.score-a.score||a.seconds-b.seconds))
    add(leaders,'small',x.model+' · '+x.valid+'/'+x.calls+' valid · '+x.seconds.toFixed(1)+' s avg')
  }
  for(const model of models){
   const card=add(box,'details','');add(card,'summary',model);
   for(const [skill,list] of Object.entries(r.skill_tables||{})){
    const x=list.find(x=>x.model===model);
    if(x)add(card,'p',skill+' · '+(x.tries?x.score+' pts · '+x.wins+'/'+x.tries+' accepted':'no attempts'))
   }
   const totals=new Map();
   for(const row of rows.filter(x=>x.model===model)){
    const t=totals.get(row.role)||{valid:0,calls:0,ms:0,tokens:0};
    for(const k of Object.keys(t))t[k]+=row[k];totals.set(row.role,t)
   }
   for(const [role,t] of totals)add(card,'small',roleLabel(role)+' · '+t.valid+'/'+t.calls+' valid · '+(t.ms/t.calls/1000).toFixed(1)+' s avg · '+t.tokens+' out')
  }
 }
 for(const [m,n] of Object.entries(r.empty_writes||{}))if(n>=2)add(o,'p',m+' · Suspended this run · '+n+' empty responses').style.color='#ff9a94';
 if(r.dev_board?.length){
  const box=add(o,'details','','queue');
  add(box,'summary','Developer ranking · '+(r.dev_board.find(x=>!(r.empty_writes?.[x.model]>=2))?.model||'All suspended'));
  add(box,'small','Accepted / scored attempts · average time to prepare accepted edits. New models start at 40 points.');
  for(const x of r.dev_board){
   if(r.empty_writes?.[x.model]>=2)continue;
   add(box,'b',x.model+' · '+x.score+' pts');
   add(box,'small',x.wins+'/'+x.tries+(x.seconds!=null?' · '+x.seconds+' s':x.speed?' · historical '+x.speed+' tok/s':''));
  }
 }
 if(!r.model_usage?.length)return;
 const panel=add(o,'details','','queue');add(panel,'summary','Ollama · usage by model');
 add(panel,'small','Reported tokens and elapsed request time. Includes retries. Missing token counts are excluded.');
 const ns=v=>(v/1e9).toFixed(2)+' s';
 const samples=r.model_usage.filter(x=>x.load_duration_samples);
 if(samples.length)add(panel,'p','Total reported load time · '+ns(samples.reduce((n,x)=>n+x.load_duration,0)));
 if(r.prefer_loaded)add(panel,'small','Loaded developer picks · '+(r.warm_picks||0)+' · ranking overrides · '+(r.warm_overrides||0));
 for(const m of r.model_usage){

  add(panel,'b',m.model);
  add(panel,'small',m.requests+' requests · '+(m.ms/1000).toFixed(1)+' s · '+m.errors+' errors · '+m.limits+' output limits');
  if(m.load_duration_samples)add(panel,'small','Load '+ns(m.load_duration)+' ('+m.load_duration_samples+'/'+m.requests+') · prompt '+(m.prompt_eval_duration_samples?ns(m.prompt_eval_duration):'n/a')+' · generation '+(m.eval_duration_samples?ns(m.eval_duration):'n/a'));
  add(panel,'p',m.input+' in / '+m.output+' out · '+(m.eval_ns?(m.measured*1e9/m.eval_ns).toFixed(1)+' tok/s':'speed unavailable'));
  if(m.limits)add(panel,'small','Review output limit and thinking settings.','queued')
 }
}

function experimentView(){
 $('parallelEdits').disabled=$('experiment').value==='off'
}
$('experiment').onchange=experimentView;
function profileView(){
 const mode=$('profile').value;
 $('profileInfo').textContent={
 fast:'Overrides below settings. At most one tool round, no self-review or delegation. Loaded model within 8 points.',
 balanced:'Uses configured checks and tools. Loaded model within 4 points.',
 quality:'Forces self-review and uses configured developer thinking from the start. Loaded model wins ties only.'
 }[mode];
 $('explore').disabled=!$('smartRoute').checked;
 $('preferLoaded').disabled=!$('smartRoute').checked;
}
$('profile').onchange=profileView;
$('smartRoute').addEventListener('change',profileView);
profileView();
function wsView(){
 const active=!!$('workspace').value;
 $('specialists').hidden=!active;
 $('draftBoard').hidden=!active;
 if($('draftBoard').dataset.ws!==$('workspace').value){
  draftCards=[];drawCards();$('boardMsg').textContent='';$('draftBoard').dataset.ws=$('workspace').value
 }
 $('wsHint').hidden=!active;
 $('recoverySettings').hidden=!active;
 $('kind').hidden=active;document.querySelector('label[for="kind"]').hidden=active;
 $('webOptions').hidden=active?false:$('kind').value==='python';
 lockView();
 $('importFiles').closest('details').hidden=active;
 $('audit').parentNode.hidden=active;
 $('multi').parentNode.hidden=active;
 $('skipBlocked').parentNode.hidden=active;
 document.querySelector('label[for="restarts"]').textContent=active?'Automatic restarts (0-10)':'Automatic restarts (0-10, shared with final review)';
 $('submit').textContent=active?'Build on work':'Build project ↗';
 if(active){
  $('kind').value='web';
  $('name').value=$('workspace').selectedOptions[0].dataset.name.slice(0,80);
  $('importFiles').value='';$('audit').checked=false;
  $('multi').checked=false;$('multi').onchange();
  parentId='';operation='auto';$('parent').textContent='';teamView();
 }
 recoveryView();
}
$('workspace').onchange=wsView;
async function loadWorkspaces(){
 const rows=await request('/workspaces');
 for(const w of rows){
  const option=new Option(w.name+' · '+w.id.slice(0,8),w.id);
  option.dataset.name=w.name;$('workspace').add(option)
 }
}
function kindChanged(){if($('workspace').value)return;const py=$('kind').value==='python';$('webOptions').hidden=py}
$('kind').onchange=()=>{clearForm();kindChanged()};
$('importFiles').onchange=()=>{$('submit').textContent=$('importFiles').files.length?'Import and build':'Build project'};
function clearForm(){$('vision_model').value='';$('visualQA').checked=true;$('automaticQA').checked=true;$('workspace').value='';wsView();operation='auto';$('lockHtml').checked=true;$('teamRules').value='';lockView();$('importFiles').value='';$('audit').checked=false;$('submit').textContent='Build project ↗';parentId='';$('parent').textContent='';$('name').value='';$('prompt').value='';$('title').textContent='New project';teamView()}
$('reset').onclick=clearForm;
$('example').onclick=()=>{clearForm();if($('kind').value==='python'){$('name').value='CSV report';$('prompt').value='Write a Python CLI that reads a UTF-8 CSV with category and amount columns, totals each category using Decimal and prints sorted JSON with two decimal places. Reject malformed amounts. Add unittest cases for empty input, duplicates, refunds and invalid values.';return}$('name').value='Orbit runner';$('prompt').value='Build a playable neon arcade game. Move a small spaceship with arrow keys to dodge falling asteroids. Draw all graphics on canvas. Show a score, start instructions, collision detection, game over and restart with Space. Fit a 960x600 viewport. Use Polish UI labels.'};
const votes=()=>[...$('votes').querySelectorAll('input')];
$('allVotes').onclick=()=>votes().forEach(x=>x.checked=true);
$('noVotes').onclick=()=>votes().forEach(x=>x.checked=false);
$('multi').onchange=()=>$('panelBox').hidden=!$('multi').checked;
function recoveryView(){
 const off=!$('diagnostician').value||$('audit').checked;
 $('restarts').disabled=off;
 if(off)$('restarts').value=0;
 const n=Number($('restarts').value);
 if($('workspace').value){
  $('retryHelp').textContent=off?'Select a final reviewer to enable restarts.':n?'Resume unfinished steps only. Each restart renews the time and repair budgets. Accepted commits stay on work.':'Off · pause after repair budget or inconclusive review';
  return
 }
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
 if($('workspace').value){
  $('lockHelp').textContent=$('lockHtml').checked?'All index.html files, including nested ones, are locked.':'Editing and creating index.html is allowed.';
  return
 }
 $('lockHelp').textContent=$('lockHtml').checked?'After initial creation, edit only app.js and style.css. Keep game text and graphics on canvas. Preserve existing features.':'HTML body and title edits allowed. Document wrapper and scripts remain protected.';
}
$('lockHtml').onchange=lockView;
function chainEditor(parent,models,value={}){
 const chains=JSON.parse(JSON.stringify(value||{}));
 const box=add(parent,'details','');
 add(box,'summary','Workspace fallback order');
 add(box,'small','After external provider errors, try these models in order, then local backups. External calls can send project data and incur charges. Use only assigned developers for Developer.');
 for(const [role,title] of Object.entries({manager:'Foreman',qa_model:'QA',reviewer:'Reviewer',diagnostician:'Diagnostician',architect:'Architect',developer:'Developer'})){
  const line=add(box,'div','','row');
  add(line,'strong',title);
  const sel=add(line,'select','');
  sel.setAttribute('aria-label',title+' backup choice');
  for(const name of models)sel.add(new Option(name,name));
  const push=add(line,'button','Add');
  push.type='button';
  const list=add(box,'div','');
  function draw(){
   list.replaceChildren();
   const items=chains[role]||[];
   items.forEach((name,i)=>{
    const remove=add(list,'button',(i+1)+'. '+name+' ×');
    remove.type='button';remove.title='Remove backup';
    remove.onclick=()=>{items.splice(i,1);if(!items.length)delete chains[role];draw()};
   });
   push.disabled=items.length>=5||!sel.value||items.includes(sel.value);
  }
  sel.onchange=draw;
  push.onclick=()=>{(chains[role]??=[]).push(sel.value);draw()};
  draw();
 }
 return chains;
}
let order={};
function showChains(value){
 if(!catalog)return;
 const zero=$('zeroBudget').checked||catalog.zero_budget;
 const models=[...catalog.models,...(zero?catalog.free_external:catalog.external)].filter(m=>!m.endsWith(':cloud')&&!m.endsWith('-cloud'));
 $('chains').replaceChildren();
 order=chainEditor($('chains'),models,value);
}
let restorePending=null,modelsReady=false;
const roleDefaults={architect:'low',qa_model:'low',manager:'on',model:'off',alternate:'off',third:'off',reviewer:'on',diagnostician:'on'};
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
 restorePending=r;showChains(r.fallbacks||{});
 if(r.zero_budget)$('zeroBudget').checked=true;
 $('autonomy').checked=r.autonomy!==false;
 $('delegation').checked=r.delegation!==false;
 $('outputTokens').value=r.output_tokens||0;
 $('contextTokens').value=r.context_tokens||16384;
 $('adaptive').checked=!!r.adaptive;
 $('experiment').value=r.experiment||'off';
 $('parallelEdits').checked=!!r.parallel_edits;
 experimentView();
 $('evidenceReview').checked=r.evidence_review!==false;
 $('autoSplit').checked=r.auto_split!==false;
 $('specialize').checked=r.specialize!==false;
 $('smartRoute').checked=!!r.smart_route;
 $('explore').checked=r.explore!==false;
 $('profile').value=r.profile||'balanced';
 $('preferLoaded').checked=r.prefer_loaded!==false;
 profileView();
 $('toolRounds').value=r.tool_rounds||0;
 $('selfReview').checked=!!r.self_review;
 $('modelTimeout').value=r.model_timeout||600;
 $('visualQA').checked=r.visual_qa!==false;
 $('automaticQA').checked=r.automatic_qa!==false;
 $('lockHtml').checked=r.lock_html!==false;
 $('teamRules').value=r.team_rules||'';
 lockView();
 for(const id of ['model','manager','manager_backup','alternate','third','reviewer','diagnostician','architect','qa_model','vision_model']){
   if(id==='vision_model'&&r[id]&&![...$(id).options].some(opt=>opt.value===r[id]))$(id).add(new Option('Unavailable · '+r[id],r[id]));
   if([...$(id).options].some(opt=>opt.value===(r[id]||'')))$(id).value=r[id]||'';
 }
 for(const id of ['minutes','repairs'])if(r[id]!=null)$(id).value=r[id];
 $('restarts').value=r.restarts||0;
 $('verbose').checked=!!r.verbose;
 $('skipBlocked').checked=r.skip_blocked!==false;
 $('multi').checked=!!r.panel?.length;$('multi').onchange();
 votes().forEach(x=>x.checked=(r.panel||[]).includes(x.value));
 teamView();restoreThinking(r);applyBudget();if(modelsReady)restorePending=null
}
function readBrief(){
 const panel=!$('team').hidden&&$('multi').checked?votes().filter(x=>x.checked&&x.value!==$('reviewer').value).map(x=>x.value):[];
 let b={zero_budget:$('zeroBudget').checked,delegation:!!$('workspace').value&&$('autonomy').checked&&$('delegation').checked,autonomy:!!$('workspace').value&&$('autonomy').checked,output_tokens:Number($('outputTokens').value),context_tokens:Number($('contextTokens').value),model_timeout:Number($('modelTimeout').value)||600,workspace:$('workspace').value,thinking:{...modeWanted},operation,panel,diagnostician:$('diagnostician').value,restarts:Number($('restarts').value),skip_blocked:$('skipBlocked').checked,third:$('team').hidden?'':$('third').value,lock_html:$('lockHtml').checked,team_rules:$('teamRules').value,manager:$('audit').checked?'':$('manager').value,alternate:$('team').hidden?'':$('alternate').value,kind:$('kind').value,verbose:$('verbose').checked,parent:parentId,automatic_qa:$('automaticQA').checked&&$('kind').value==='web'&&!$('audit').checked,audit:$('audit').checked};for(const id of ['name','model','prompt','repairs','minutes','reviewer'])b[id]=$(id).value;for(const id of ['architect','qa_model'])b[id]=b.workspace?$(id).value:'';b.experiment=b.workspace?$('experiment').value:'off';b.parallel_edits=b.experiment!=='off'&&$('parallelEdits').checked;b.evidence_review=!!b.workspace&&$('evidenceReview').checked;b.auto_split=!!b.workspace&&$('autoSplit').checked;b.specialize=!!b.workspace&&$('specialize').checked;b.adaptive=!!b.workspace&&$('adaptive').checked;b.smart_route=!!b.workspace&&$('smartRoute').checked;b.profile=b.workspace?$('profile').value:'balanced';b.explore=b.smart_route&&$('explore').checked;b.prefer_loaded=b.smart_route&&$('preferLoaded').checked;b.tool_rounds=b.workspace?Number($('toolRounds').value):0;b.self_review=!!b.workspace&&$('selfReview').checked;b.fallbacks=b.workspace?order:{};b.manager_backup=b.workspace&&b.manager?$('manager_backup').value:'';b.cards=b.workspace?draftCards:[];b.visual_qa=!!b.workspace&&b.automatic_qa&&$('visualQA').checked;b.vision_model=b.visual_qa?$('vision_model').value:'';return b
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
function checkpointPanel(panel,t,r){
 const cp=r.workspace_checkpoint, index=(r.tickets||[]).findIndex(x=>x.status!=='done');
 if(!cp||index<0){
  add(panel,'small','No unfinished checkpoint available. Restart remaining creates a new plan.');
  return;
 }
 const box=add(panel,'div','');
 add(box,'h3','Saved checkpoint · step '+(index+1)+' of '+r.tickets.length);
 add(box,'p',r.tickets[index].task);
 add(box,'small',(cp.phase||'Saved')+' · '+Math.ceil(cp.seconds||0)+'s used · '+cp.repairs+' repairs left');
 add(box,'p',cp.candidate?'Resume restores pending edits and reruns checks.':'Resume keeps the plan and saved tests. The unfinished step will read the workspace again.');
 add(box,'small','Retry step drops pending edits and renews time and repair limits. Both actions keep accepted commits and create a separate build.');
 const options=add(box,'details','');
 add(options,'summary','Change models before continuing');
 const team=add(options,'div','');
 const selectors={};
 let loaded=false;
 options.ontoggle=async()=>{
  if(!options.open||loaded)return;
  loaded=true;
  team.textContent='Loading models...';
  try{
   const list=await request('/developer/models');
   const free=r.zero_budget||list.zero_budget;
   const models=[...list.models,...(free?list.free_external:list.external)].filter(m=>!m.endsWith(':cloud')&&!m.endsWith('-cloud'));
   team.replaceChildren();
   resumedOrder=chainEditor(team,models,r.fallbacks);
   add(team,'small',free?'Zero Budget stays on.':'External models may send project data and incur charges.');
   for(const [role,title] of Object.entries({model:'Developer',alternate:'Alternate',third:'Third',manager:'Manager',reviewer:'Reviewer',architect:'Architect',qa_model:'QA',diagnostician:'Final reviewer'})){
    if(!r[role])continue;
    const label=add(team,'label',title);
    const select=selectors[role]=add(label,'select','');
    select.setAttribute('aria-label','Resume '+title);
    if(!models.includes(r[role]))select.add(new Option('Unavailable · '+r[role],r[role]));
    for(const model of models)select.add(new Option(model,model));
    select.value=r[role];
   }
   if(r.visual_qa&&r.automatic_qa){
    const select=selectors.vision_model=add(add(team,'label','Vision observer (local)'),'select','');
    select.setAttribute('aria-label','Resume Vision observer');
    select.add(new Option('Auto · assigned local vision models',''));
    if(r.vision_model&&!(list.vision||[]).includes(r.vision_model))select.add(new Option('Unavailable · '+r.vision_model,r.vision_model));
    for(const m of list.vision||[])select.add(new Option(m,m));
    select.value=r.vision_model||'';
    add(team,'small','Screenshots stay local. Reviewers receive text findings.');
   }
   if(r.manager){
    const select=selectors.manager_backup=add(add(team,'label','Foreman backup'),'select','');
    select.setAttribute('aria-label','Resume foreman backup');
    select.add(new Option('Auto · local team',''));
    for(const m of list.models.filter(m=>!m.endsWith(':cloud')&&!m.endsWith('-cloud')))select.add(new Option(m,m));
    select.value=r.manager_backup||'';
   }
  }catch(e){team.textContent=e.message;loaded=false}
 };
 let resumedOrder=null;
 const labelQA=add(box,'label','QA instructions or test for this step (optional)');
 const operatorQA=add(labelQA,'textarea','');
 operatorQA.rows=4;
 operatorQA.maxLength=2000;
 operatorQA.placeholder='Describe the test, setup and expected outcome. Polish or English.';
 operatorQA.style.width='100%';
 add(box,'small','Instructions start a fresh QA round on Resume, retaining pending edits and accepted work. No secrets. Pasted code is not executed.');
 const qaRoundLabel=add(box,'label','');
 const qaRound=add(qaRoundLabel,'input','');qaRound.type='checkbox';qaRound.style.width='auto';
 qaRoundLabel.append(document.createTextNode(' Start a fresh QA round without discarding pending edits'));
 add(box,'small','Resume keeps the current candidate and remaining time/repair budget. Retry step discards only the unaccepted candidate and renews the limits. Completed steps stay committed.');
 const actions=add(box,'div','','row');
 const note=add(box,'small','');note.setAttribute('role','status');
 for(const [mode,label] of [['resume','Resume'],['retry','Retry step']]){
  const btn=add(actions,'button',label,mode==='resume'?'primary':'');
  btn.type='button';
  btn.onclick=async()=>{
   if(mode==='retry'&&!confirm('Retry this step from the last accepted commit? Pending edits will be discarded in the new run. Completed steps stay committed; the old paused build remains available.'))return;
   const roles=Object.fromEntries(Object.entries(selectors).map(([role,select])=>[role,select.value]));
   for(const el of actions.children)el.disabled=true;
   if(resumedOrder)roles.fallbacks=JSON.stringify(resumedOrder);
   if(operatorQA.value.trim())roles.operator_qa=operatorQA.value.trim();
   if(qaRound.checked)roles.new_qa_round='1';
   note.textContent='Checking saved work...';
   try{
    const result=await request('/projects/'+encodeURIComponent(t.id)+'/workspace-continue?mode='+mode,roles);
    key=result.id;last='';note.textContent='Queued';refresh()
   }catch(e){note.textContent=e.message;for(const el of actions.children)el.disabled=false}
  };
 }
 add(panel,'small','Restart remaining opens the original form for a new plan.');
}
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
function modelSummary(t,r){
 const side=$('buildSide'),config={...r,...t.selected_team};
 const changed=side.dataset.key!==t.id;
 side.dataset.key=t.id;
 $('sideTitle').textContent=config.name||'Build';
 $('sideRef').textContent=t.id.slice(0,8)+' · '+t.status;
 $('sideEmpty').hidden=true;
 $('sideData').hidden=false;
 const team=new Map(),last=new Map();
 function role(model,title,slot){
  if(!model)return;
  if(!team.has(model))team.set(model,[]);
  const mode=config.thinking?.[slot];
  team.get(model).push(title+(mode?' · '+mode.toUpperCase():''));
 }
 role(config.manager,foremanLabel,'manager');
 if(!config.audit){
  role(config.model,'Developer 1','model');role(config.alternate,'Developer 2','alternate');role(config.third,'Developer 3','third')
 }
 role(config.architect,'Architect','architect');role(config.qa_model,'QA engineer','qa_model');if(config.visual_qa)role(config.vision_model||r.visual_model||'Auto · local','Vision observer','vision_model');
 role(config.reviewer,'Reviewer','reviewer');role(config.diagnostician,'Final review','diagnostician');
 for(const model of config.panel||[])role(model,'Panel','reviewer');
 for(const e of r.events||[]){
  if(e.event==='attempt')last.set(e.model,'Attempt '+e.attempt+' · step '+e.step);
  if(e.event==='review')last.set(e.model,'Reviewed changes · '+(e.defects||[]).length+' blockers');
  if(e.event==='manager_decision')last.set(config.manager,'Assessed stage · '+e.action);
  if(e.event==='assignments')last.set(config.manager,'Assigned tasks')
 }
 const a=r.activity;
 if(a?.actor&&team.has(a.actor))last.set(a.actor,a.label);
 for(const [model,action] of Object.entries(r.model_last||{}))last.set(model,action);
 const box=$('modelRows');
 box.replaceChildren();
 $('sideCount').textContent=team.size;
 if(!team.size)add(box,'p','No models recorded');
 for(const [model,roles] of team){
  const row=add(box,'div','','agentRow');
  const live=t.status==='running'&&a?.actor===model&&t.error!=='Force stop requested';
  if(live)row.classList.add('isLive');
  add(row,'b',model);
  add(row,'small',roles.join(' / '));
  add(row,'div',live?'● '+a.label:last.get(model)||(t.status==='queued'?'Waiting':'No recorded activity'),'actionLine')
 }
 const opts=$('sideSettings');opts.replaceChildren();
 function field(name,value){
  if(value==null||value==='')return;
  const row=add(opts,'div','','setting');
  add(row,'span',name);add(row,'b',typeof value==='boolean'?(value?'On':'Off'):String(value))
 }
 const ws=config.workspace;
 const label=ws&&[...$('workspace').options].find(x=>x.value===ws)?.dataset.name;
 field('Source',ws?'Workspace · '+(label||ws.slice(0,8)):'Standard project');
 if(ws)field('Branch','work');
 field('Mode',config.audit?'Review only':({auto:'Build',resume:'Continue',revise:'Revise',replan:'Reset plan'}[config.operation]||'Build'));
 if(!ws)field('Project type',config.kind==='python'?'Python CLI':'Web');
 if(ws){field('Visual QA',!!config.visual_qa);field('Diagnostics',config.autonomy);field('Delegation',config.delegation);field('Context',config.context_tokens||16384);field('Output',config.output_tokens?Math.min(config.output_tokens,config.context_tokens/2):'Auto');field('Model timeout',(config.model_timeout||600)+' s')}
 if(config.minutes!=null)field('Time budget',config.minutes+' min');
 field('Repair limit',config.repairs);
 if(ws){field('A/B',config.experiment||'off');field('Parallel edits',!!config.parallel_edits);field('Evidence review',!!config.evidence_review);field('Split large tasks',!!config.auto_split);field('Specialties',!!config.specialize);field('Profile',config.profile||'balanced');field('Prefer loaded',!!config.prefer_loaded);field('Adaptive budgets',!!config.adaptive);field('Smart routing',!!config.smart_route);field('Exploration',!!config.explore);field('Tool rounds',config.tool_rounds||0);field('Self-review',!!config.self_review)}
 if(ws)field('Restarts used',(r.restart_history?.length||0)+' / '+(config.restarts||0));
 if(!ws){field('Auto restarts',config.restarts);if(config.manager)field('Skip blocked',config.skip_blocked)}
 if(ws||config.kind!=='python'){
  field('Lock index.html',config.lock_html);field('Automatic QA',!!config.automatic_qa);
 }
 field('Verbose log',config.verbose);
 if(!ws)field('Panel review',!!config.panel?.length);
 $('sidePrompt').textContent=config.prompt||'No brief recorded';
 $('sideRules').textContent=config.team_rules?'Shared instructions\n'+config.team_rules:'';
 $('sideRules').hidden=!config.team_rules;
 if(changed)side.scrollTop=0
}
let followSpace='',followSource='',followData=null,followEdit='',followVersion=0,followSeq=0,followSaving=false;
function resetFollow(){
 followEdit='';$('followText').value='';$('followPriority').value='normal';$('followCancel').hidden=true;
 $('followAdd').textContent='Add to queue'
}
function followSelect(t,r){
 const space=r.workspace||t.selected_team?.workspace||'';
 $('follow').hidden=!space;
 if(followSource===t.id&&space===followSpace)return;
 if(space!==followSpace){$('followStatus').replaceChildren();resetFollow();$('followRows').replaceChildren();$('followCount').textContent='';$('followStatus').textContent=''}
 followSpace=space;followSource=t.id;followData=null;followSeq++;
 $('followMessage').textContent='';$('followAdd').disabled=$('followPause').disabled=true;
 $('followHelp').textContent='New tasks copy team, limits and shared rules from '+t.id.slice(0,8)+'. Each starts a new build on work with its own brief. Backlog cards are not copied.';
 if(space)followLoad()
}
function followDraw(q){
 followData=q;$('followCount').textContent=q.items.length+' waiting';
 const status=$('followStatus');status.replaceChildren();
 add(status,'p',q.paused?(q.reason||'Queue paused')+' Resume starts the next waiting task after any active build. It does not retry failed work.':q.active?'Starts after a successful build.':'Idle. New tasks start immediately.');
 const target=q.active||q.latest;
 if(target&&target!==key)add(status,'button',(q.active?'Open active ':'Open latest ')+target.slice(0,8)).onclick=()=>{key=target;last='';refresh()};
 $('followPause').textContent=q.paused?'Resume queue':'Pause queue';
 $('followPause').disabled=$('followAdd').disabled=false;
 const list=$('followRows');list.replaceChildren();
 q.items.forEach((v,i)=>{
  const box=add(list,'div',null,'followItem');
  add(box,'b',(i+1)+' · '+v.priority+' · '+v.model);
  add(box,'p',v.prompt).style.whiteSpace='pre-wrap';
  const actions=add(box,'div',null,'row');
  function button(label,fn,disabled=false){const btn=add(actions,'button',label);btn.onclick=fn;btn.disabled=disabled}
  button('↑',()=>followSend('up',v.id),q.items[i-1]?.priority!==v.priority);
  button('↓',()=>followSend('down',v.id),q.items[i+1]?.priority!==v.priority);
  button('Edit',()=>{
   if($('followText').value&&!confirm('Replace the current draft?'))return;
   followEdit=v.id;followVersion=q.version;$('followText').value=v.prompt;$('followPriority').value=v.priority;
   $('followAdd').textContent='Save changes';$('followCancel').hidden=false;$('followText').focus()
  });
  button('Remove',()=>{if(confirm('Remove this waiting task?'))followSend('remove',v.id)})
 })
}
async function followLoad(){
 if(!followSpace||followSaving)return;
 const seq=++followSeq;
 try{const q=await request('/workspaces/'+followSpace+'/queue');
 if(seq===followSeq&&JSON.stringify(q)!==JSON.stringify(followData))followDraw(q)
 }catch(e){if(seq===followSeq)$('followMessage').textContent=e.message}
}
async function followSend(action,item=''){
 if(!followData||followSaving||key!==followSource)return;
 const space=followSpace,source=followSource;
 const payload={action,item,source,version:action==='edit'?followVersion:followData.version};
 if(action==='add'||action==='edit'){
  payload.prompt=$('followText').value.trim();payload.priority=$('followPriority').value;
  if(payload.prompt.length<3){$('followMessage').textContent='Enter a longer brief.';return}
 }
 followSaving=true;followSeq++;$('followAdd').disabled=true;$('followMessage').textContent='Saving...';
 try{
  const q=await request('/workspaces/'+space+'/queue',payload);
  if(source!==followSource)return;
  if(action==='add'||action==='edit'||(action==='remove'&&item===followEdit))resetFollow();
  followDraw(q);$('followMessage').textContent='Saved.'
 }catch(e){if(source===followSource)$('followMessage').textContent=e.message+(followEdit?' Reopen Edit to update the current version.':'')}
 finally{followSaving=false;$('followAdd').disabled=!followData;followLoad()}
}
$('followAdd').onclick=()=>followSend(followEdit?'edit':'add',followEdit);
$('followCancel').onclick=resetFollow;
$('followPause').onclick=()=>followSend(followData.paused?'resume':'pause');
setInterval(()=>{if($('follow').open&&!document.hidden)followLoad()},5000);

function renderBuild(t){
const r=t.result||{},o=$('out');o.replaceChildren();
const h=add(o,'div','','row');add(h,'h2',r.name||'Build');add(h,'b',t.status==='done'?(r.passed?'Checks passed':r.issues?.length?'Issues found':'Saved'):t.status,t.status==='done'&&!r.passed?'queued':t.status);
if(['running','queued'].includes(t.status)){
 const stop=add(h,'button',t.error==='Force stop requested'?'Stopping...':'Force stop','failed');
 stop.style.borderColor='#e77960';
 stop.disabled=t.error==='Force stop requested';
 stop.onclick=async()=>{
  if(!confirm('Stop this build now? Unfinished edits will be discarded. Saved stages will remain.'))return;
  stop.disabled=true;stop.textContent='Stopping...';
  try{await request('/projects/'+t.id+'/force-stop',{})}
  catch(e){stop.disabled=false;stop.textContent='Force stop';error(e)}
  refresh()
 }
}
followSelect(t,r);modelSummary(t,r);runBoard(o,r,t);
const allReviews=r.reviews||[],counts=add(o,'div','','counts');
function counter(title,list){
 const box=add(counts,'span',title),bad=list.filter(x=>x.defects?.some(y=>y.trim())).length;
 add(box,'b','✓ '+(list.length-bad),'done').title='No blocking defects';
 add(box,'b','✕ '+bad,'failed').title='Blocking defects'
}
if(r.review_step)counter('Step '+r.review_step,allReviews.filter(x=>x.step===r.review_step));
counter('Build reviews',allReviews);
if(r.restart_history?.length){
 const box=add(o,'details','');add(box,'summary','Automatic restarts · '+r.restart_history.length+' / '+r.restarts);
 for(const item of r.restart_history){
  add(box,'b','Step '+item.step+' · '+(item.actor||'Replanning'));
  add(box,'p',item.reason);
  if(item.diagnosis)add(box,'p',item.diagnosis.cause);
  if(item.strategy)add(box,'p',item.strategy)
 }
}
if(r.team_events?.length){
 const events=add(o,'details','');
 add(events,'summary','Team history · '+r.team_events.length);
 for(const item of r.team_events.slice().reverse())add(events,'p',item.event+' · '+item.task+' · '+item.detail);
}
if(r.manual_history?.length){
 const saved=r.manual_history.at(-1);
 add(o,'small',(saved.mode==='retry'?'Retry step':'Resumed checkpoint')+' · step '+saved.step+' · '+saved.phase)
}else if(r.retry_of)add(o,'small','Automatic restart · '+r.restarts+' remaining');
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
    add(v,'b',roleLabel(a.role)+' · '+a.model+' · '+a.decision);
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
  add(diag,'small','Developer · '+n.model+' | Foreman (Sztygar) · '+(n.manager||'Off')+' | Review · '+(n.reviewer||'Off'));

 }
}
if(r.resource_events?.length){
 const box=add(o,'section','','activity');
 add(box,'b','Inference diagnostics');
 for(const e of r.resource_events.slice(-5)){
  const resumed=e.action==='Inference resumed';
  add(box,'p',[e.model,e.stage,e.status?'HTTP '+e.status:'',e.context?e.context+' ctx':''].filter(Boolean).join(' · '));
  add(box,'div',resumed?e.action:e.message+' '+e.action,resumed?'':'failed');
 }
}
const liveAction=t.status==='running'&&t.error!=='Force stop requested'&&!!r.activity;
if(r.activity){
 const a=r.activity,box=add(o,'section','','activity'),head=add(box,'div','','row');
 add(head,'b',roleLabel(a.role)+' · '+a.actor+(a.thinking?' · Thinking '+a.thinking.toUpperCase():''));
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
 if(r.foreman_switches?.length)add(card,'small','Last fallback · '+r.foreman_switches.at(-1).backup);
 add(card,'b','Foreman (Sztygar) · '+(r.manager||''));
 if(t.status==='running'){
  let status='Waiting for worker';
  if(a){
   status=roleLabel(a.role)===foremanLabel?a.label.replace('Manager · ',''):a.role==='Diagnostician'?'Failure analysis in progress':'Waiting for '+a.actor+' · '+a.label.replace(' · '+a.actor,'');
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
  const label=x.status==='active'&&['paused','failed'].includes(t.status)?'unfinished':(x.status||'pending');
  add(line,'b',(i+1)+' · '+label+' · '+x.owner+' · '+(x.tries??0)+(x.tries===1?' attempt':' attempts'));
  add(line,'span',(x.kind?'['+x.kind+'] ':'')+x.task);add(line,'small','Check: '+x.check);
  if(x.directive){
   const rule=x.directive,section=add(line,'details','');section.open=x.status==='active';
   add(section,'summary',rule.priority+' · '+rule.problem);
   for(const [key,title] of [['required_changes','Implement'],['forbidden_approaches','Avoid'],['forbidden_literals','Remove exact code'],['acceptance_criteria','Verify']])
    for(const text of rule[key]||[])add(section,'small',title+' · '+text);
   if(x.verification)add(section,'p',x.verification);
   for(const e of x.proof||[])add(section,'pre',e.file+' · '+e.quote);
   for(const old of x.retired||[])add(section,'small','Retired · '+old.required_changes.join(' / '))
  }
  if(x.note)add(line,'span',x.note)
 }
 if(r.memory?.length){const history=add(board,'details','');add(history,'summary','Project memory · last '+r.memory.length);
 for(const entry of r.memory)add(history,'small',entry.owner+' · '+entry.task)}
}
for(const v of r.inspections||[]){
 const row=add(o,'details','');add(row,'summary',v.kind+' · '+v.decision+' · read only');add(row,'p',v.reason);
 for(const issue of v.issues)add(row,'p',issue,'failed')
}
if(r.tool_history?.length||r.self_reviews?.length){
 const tools=add(o,'details','');add(tools,'summary','Developer tools and self-review');
 for(const x of r.tool_history||[])add(tools,'p','#'+x.step+' · '+x.model+' · '+x.tool+' '+x.query+' · '+x.summary);
 for(const x of r.self_reviews||[])add(tools,'p','#'+x.step+' · '+x.model+' · '+x.summary+' '+x.defects.join(' | '),x.defects.length?'failed':'done')
}
if(r.handoffs?.length){
 const d=add(o,'details','');add(d,'summary','Agent handoffs · '+r.handoffs.length);
 for(const h of r.handoffs){
 add(d,'p','Step '+h.step+' · '+roleLabel(h.role)+' ('+h.model+') · '+h.action+' → '+h.target);
 add(d,'small',h.reason+' '+h.findings)
 }
}
if(r.incidents?.length||r.failure_trace){
 const box=add(o,'details','');add(box,'summary','Diagnostics · '+(r.incidents||[]).length+' rejected attempts');
 for(const h of r.incidents||[]){
 const row=add(box,'details','');add(row,'summary','Step '+h.step+' · attempt '+h.attempt+' · '+(h.diagnosed_by||h.actor));
 if(h.advice)for(const [k,v] of Object.entries(h.advice))add(row,'p',k+' · '+v);
 add(row,'pre',h.error);add(row,'pre',h.diff)
 }
 if(r.failure_trace)add(box,'pre',r.failure_trace)
}
if(r.architecture){
 const box=add(o,'details','');add(box,'summary','Architecture · '+r.architect);
 add(box,'p',r.architecture.approach);
 for(const [key,title] of [['dependencies','Dependencies'],['risks','Risks'],['checks','Acceptance checks']]){
  add(box,'b',title);for(const item of r.architecture[key])add(box,'p',item)
 }
}
if(r.qa_rechecks?.length){
 const box=add(o,'details','');add(box,'summary','QA rechecks · '+r.qa_rechecks.length);
 for(const x of r.qa_rechecks)add(box,'p',(x.confirmed?'Reproduced':'Inconsistent')+' · '+x.name+' · '+x.first+' / '+x.second)
}
if(r.visual_frames?.length||r.visual_results?.length){
 const box=add(o,'details','');
 add(box,'summary','Visual QA · '+r.visual_model+' · '+(r.visual_frames||[]).length+' frames');
 for(const x of r.visual_results||[])add(box,'p',x.status+' · '+x.name+' · '+x.evidence+' ('+x.frames.join(', ')+')');
 for(const f of r.visual_frames||[]){
  add(box,'p','#'+f.number+' · '+f.ms+' ms · '+JSON.stringify(f.action));
  const img=add(box,'img','');img.style.width='100%';img.loading='lazy';img.src='data:image/jpeg;base64,'+f.image
 }
}
if(r.qa_skipped?.length){
 const skipped=add(o,'details','');skipped.open=true;
 add(skipped,'summary','QA · UNVERIFIED · '+r.qa_skipped.length,'queued');
 for(const item of r.qa_skipped)add(skipped,'p',item.name+' · '+item.detail)
}
if(r.qa_cases?.length){
 const q=add(o,'details','');q.open=true;
 const n=(r.qa_results||[]).filter(x=>x.status==='PASS').length;
 add(q,'summary','Automatic QA · '+n+'/'+r.qa_cases.length+' passed · '+(r.qa_previous||0)+' saved cases');
 r.qa_cases.forEach((c,i)=>{
  const row=r.qa_results?.[i],d=add(q,'details','');
  add(d,'summary',(row?.status||'PENDING')+' · '+c.name,row&&row.status!=='PASS'?'failed':'');
  if(row)add(d,'p',row.detail+(row.elapsed_ms!=null?' · '+row.elapsed_ms+' ms':''));
  for(const s of row?.trace||[]){
   const step=add(d,'div','','card14');
   add(step,'b',s.step+'. '+s.action+' '+s.selector+' · '+s.status+' · '+s.ms+' ms',s.status==='OK'?'done':'failed');
   if(s.observed!=null)add(step,'small','Observed · '+s.observed)
  }
  if(r.qa_failure_frames?.[i]){
   const img=add(d,'img','');img.alt='Browser state at failure';img.style.width='100%';
   img.src='data:image/jpeg;base64,'+r.qa_failure_frames[i]
  }
  add(d,'pre',JSON.stringify(c.steps,null,2))
 })
}
if(r.workspace_final)add(o,'p','Final reviewer · '+r.diagnostician+' · '+r.workspace_final.decision+' · '+r.workspace_final.reason);
if(r.test_output){const d=add(o,'details','');d.open=true;add(d,'summary','Python unittest');add(d,'pre',r.test_output)}
if(r.events){const d=add(o,'details','');add(d,'summary','Execution log');add(d,'pre',r.events.map(v=>v.seconds+' s · '+v.event+' '+(v.action||'')+' '+(v.strategy||v.reason||v.model||'')).join('\n'))}
if(r.draft&&t.status==='failed'){const d=add(o,'details','');add(d,'summary','Rejected draft · inspect only');for(const [file,code] of Object.entries(r.draft)){add(d,'b',file);add(d,'pre',code)}}
if(r.prompt)add(o,'p',r.prompt);
if(r.checked_candidate&&['failed','paused'].includes(t.status))add(o,'a','Download candidate ZIP (unapproved)').href='/projects/'+t.id+'/candidate.zip';
if(!r.workspace&&r.kind==='web'&&typeof r.lock_html==='boolean')add(o,'small',r.lock_html?'HTML lock · ON':'HTML lock · OFF');
if(r.team_rules){const d=add(o,'details','');add(d,'summary','Shared instructions');add(d,'p',r.team_rules)}
if(r.plan){const d=add(o,'details','');add(d,'summary','Implementation plan');add(d,'p',r.plan)}
for(const line of r.log||[])add(o,'div','› '+line);
if(r.minutes&&t.status!=='running')add(o,'small',(r.seconds||0)+' s · '+r.minutes+' min budget · '+r.repairs+' repairs allowed');
for(const v of r.reviews||[]){const d=add(o,'details','');d.open=true;add(d,'summary','Code review '+v.round+' · '+r.reviewer);add(d,'p',v.summary);for(const e of v.defects)add(d,'p',e,'failed')}
if(r.retained)add(o,'p','Previous files retained. Download and Continue use the parent version.','queued');
if(r.diff){const d=add(o,'details','');add(d,'summary','View changes');add(d,'pre',r.diff)}
if(t.error)add(o,'p',t.error,'failed');
if(t.status==='running'&&!t.error)add(o,'button','Pause after stage').onclick=async()=>{try{await request('/projects/'+t.id+'/pause',{})}catch(e){error(e)}refresh()};
if(r.workspace){
 if(r.image){const box=add(o,'details','');add(box,'summary','Chromium preview');add(box,'img','').src='data:image/jpeg;base64,'+r.image}
 const panel=add(o,'section','','queue');
 add(panel,'b','Workspace · work');
 for(const entry of r.commits||[]){
  add(panel,'p',entry.id.slice(0,10)+' · '+entry.paths.join(', '));
  add(panel,'small',entry.checks)
 }
 if(r.pause_reason)add(panel,'p',r.pause_reason,'failed');
 add(panel,'a','Review in Workspaces').href='/workspace?id='+encodeURIComponent(r.workspace);
 if(['paused','failed'].includes(t.status))checkpointPanel(panel,t,r);
 if(['paused','failed'].includes(t.status))add(panel,'button','Restart remaining').onclick=()=>{
  clearForm();$('workspace').value=r.workspace;
  if(!$('workspace').value)return error(Error('Workspace not available. Reload Developer.'));
  wsView();restore(r);
  const remaining=(r.tickets||[]).filter(x=>x.status!=='done').map(x=>x.task);
  $('prompt').value=remaining.length>1?remaining.map((v,i)=>(i+1)+'. '+v).join('\n'):remaining[0]||r.prompt;
  if(r.cards?.length){
   draftCards=r.cards.filter((x,i)=>r.tickets?.[i]?.status!=='done');drawCards();$('draftBoard').open=true;$('prompt').value=r.prompt
  }
  $('prompt').focus()
 };
 return
}
if(r.image){add(o,'small','Chromium screenshot · 960 × 600');const im=add(o,'img','');im.alt='Project preview';im.src='data:image/jpeg;base64,'+r.image}
if(r.after){add(o,'small','After Space and ArrowRight');add(o,'img','').src='data:image/jpeg;base64,'+r.after}
if(['failed','paused'].includes(t.status)&&r.prompt&&!r.files)add(o,'button','Retry brief').onclick=()=>{clearForm();$('kind').value=r.kind||'web';kindChanged();$('prompt').value=r.prompt;$('name').value=r.name;parentId=r.parent||'';if(parentId)operation='revise';if(parentId)$('parent').textContent='Based on '+parentId.slice(0,8);if([...$('model').options].some(opt=>opt.value===r.model))$('model').value=r.model;restore(r);$('prompt').focus()};
if(!r.files||['running','queued'].includes(t.status))return;
if(r.kind!=='python')add(o,'small','Only executed browser checks are verified. Verify gameplay and inspect the code before running it locally.');
const bar=add(o,'div','','row');add(bar,'a','Copy to workspace').href='/workspace?source='+encodeURIComponent(t.id);add(bar,'a','Download ZIP','primary').href='/projects/'+t.id+'/zip';
function prepare(mode){
 operation=mode==='Continue'?'resume':mode==='Reset plan'?'replan':'revise';
 $('workspace').value='';wsView();$('importFiles').value='';$('kind').value=r.kind||'web';kindChanged();parentId=t.id;$('title').textContent=mode;$('name').value=r.name;
 $('parent').textContent='Based on '+r.name+' · '+t.id.slice(0,8);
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
 const btn=add(el,'button',all?'Delete all projects':rows[0]?.workspace?'Delete build':'Delete project','removeProject');
 btn.type='button';
 btn.disabled=!rows.length||rows.some(r=>!finishedBuild(r));
 if(btn.disabled)btn.title='Wait for queued or active builds to finish, or pause them first.';
 btn.onclick=async()=>{
  if(removing)return;
  const ids=rows.map(r=>r.id),root=all?'*':rows[0].root;
  const target=all?'ALL '+new Set(rows.map(projectGroup)).size+' projects':rows[0].name+' ('+root.slice(0,8)+')';
  const warning=!all&&rows[0].workspace?'Delete this build log and review history? Workspace files and local Git commits will remain.':'Permanently delete '+target+'?\n\n'+ids.length+' versions including files, reviews, checkpoints and logs will be lost. This cannot be undone.';
  const confirmation=all?'DELETE ALL':'DELETE PROJECT';
  if(all?prompt(warning+'\n\nType DELETE ALL to confirm.')!==confirmation:!confirm(warning))return;
  removing=true;btn.disabled=true;
  try{
   const result=await request('/projects/delete',{root,ids,confirmation});
   if(ids.includes(parentId))clearForm();
   if(ids.includes(key)){
    key=last=renderedId=renderedText='';
    followSelect({id:''},{});$('sideData').hidden=true;$('sideEmpty').hidden=false;$('sideTitle').textContent='Build details';$('sideRef').textContent='';$('out').replaceChildren();add($('out'),'h2','Build preview');add($('out'),'p','Select a project or start a new one.');
   }
   $('jobs').dataset.sig='';
   $('removeNotice').textContent='Deleted '+result.projects+' project(s), '+result.deleted+' version(s).';
  }catch(e){$('removeNotice').textContent=e.message}
  finally{removing=false;btn.disabled=false;refresh()}
 }
}
function projectGroup(row){return row.workspace?'ws:'+row.workspace:'project:'+row.root}
async function refresh(){if(busy||removing)return;busy=true;try{
const rows=await request('/projects');if(!key&&rows.length)key=rows[0].id;
if(removing)return;
const signature=JSON.stringify(rows)+key;
if($('jobs').dataset.sig!==signature){
$('jobs').dataset.sig=signature;$('jobs').replaceChildren();const groups=new Map();
for(const row of rows){const id=projectGroup(row);if(!groups.has(id))groups.set(id,[]);groups.get(id).push(row)}
for(const group of groups.values()){
 const d=add($('jobs'),'details','');d.open=group.some(x=>x.id===key);add(d,'summary',group[0].name+' ('+group.length+')'+(group[0].workspace?' · '+group[0].workspace.slice(0,8):''));
 for(const [i,row] of group.entries()){let b=add(d,'button','v'+(group.length-i)+' · '+(row.audit?'Review':'Build')+' · '+row.id.slice(0,8),row.id===key?'selected':'');add(b,'small',row.status+' · '+new Date(row.created*1000).toLocaleString(),row.status);b.onclick=()=>{key=row.id;last='';refresh()};if(row.workspace&&row.id===key)removalButton(d,[row],false)}
 if(!group[0].workspace)removalButton(d,group,false)
}
$('removeAll').replaceChildren();if(rows.length)removalButton($('removeAll'),rows,true);
}
if(key&&last!==key){const t=await request('/tasks/'+key);if(!removing&&t.id===key){show(t);if(['failed','paused','done'].includes(t.status))last=key}}
}catch(e){error(e)}finally{busy=false}}
let catalog;
function applyBudget(){
 if(!catalog)return;
 const zero=$('zeroBudget').checked||catalog.zero_budget;
 const hidden=catalog.external.filter(m=>!catalog.free_external.includes(m));
 $('budgetHidden').textContent=catalog.zero_budget?'Server Zero Budget blocks paid providers.':
  zero&&hidden.length?'Zero Budget hides '+hidden.length+' external model(s)'+(hidden.some(m=>m.startsWith('gemini-api::'))?' including Gemini':'')+'.':'';
 const blocked=m=>zero&&(m.endsWith(':cloud')||m.endsWith('-cloud')||
   (catalog.external.includes(m)&&!catalog.free_external.includes(m)));
 for(const id of Object.keys(roleDefaults)){
  const select=$(id);
  for(const opt of select.options){
   if(!opt.value)continue;
   if(catalog.external.includes(opt.value)||opt.value.endsWith(':cloud')||opt.value.endsWith('-cloud')){
    opt.disabled=opt.hidden=blocked(opt.value);
   }
  }
  if(blocked(select.value)){
   select.value='';
   syncThinking(id);
  }
 }
 for(const vote of votes()){
  vote.disabled=blocked(vote.value);
  if(vote.disabled)vote.checked=false;
 }
}
$('zeroBudget').onchange=()=>{applyBudget();showChains(order)};
let catalogRevision=0;
function reloadCatalog(){
 const revision=++catalogRevision;
 return request('/developer/models').then(v=>{
 if(revision!==catalogRevision||JSON.stringify(catalog)===JSON.stringify(v))return;
 const prev=modelsReady?Object.fromEntries(Object.keys(roleDefaults).map(id=>[id,$(id).value])):null;
 const checked=new Set(votes().filter(x=>x.checked).map(x=>x.value));
 for(const id of Object.keys(roleDefaults)){
  const s=$(id);
  while(s.options.length>(id==='model'?0:1))s.remove(s.options.length-1)
 }
 const backup=$('manager_backup'),priorBackup=backup.value;
 backup.options.length=1;
 for(const m of v.models.filter(m=>!m.endsWith(':cloud')&&!m.endsWith('-cloud')))backup.add(new Option(m,m));
 if(v.models.includes(priorBackup))backup.value=priorBackup;
 const vision=$('vision_model'),priorVision=vision.value;
 vision.options.length=1;
 for(const m of v.vision||[])vision.add(new Option(m,m));
 if(priorVision&&!(v.vision||[]).includes(priorVision))vision.add(new Option('Unavailable · '+priorVision,priorVision));
 vision.value=priorVision;
 $('votes').replaceChildren();
 $('externalWarning')?.remove();
 catalog=v;showChains(order);
 if(v.zero_budget){$('zeroBudget').checked=true;$('zeroBudget').disabled=true}
 if(v.external.length){
  const warning=document.createElement('small');
  warning.id='externalWarning';warning.style.color='#ffcc87';
  warning.textContent='External roles can send code, logs and text findings to providers. Visual QA screenshots stay local. Free.ai spends balance tokens. Paid calls may repeat on retries.';
  $('model').after(warning);
  if(!v.models.length)$('model').add(new Option('Choose a model',''));
 }
 for(const m of [...v.models,...v.external]){const l=add($('votes'),'label',''),c=add(l,'input','');c.type='checkbox';c.value=m;l.append(document.createTextNode(' '+m));for(const id of ['model','reviewer','manager','alternate','third','diagnostician','architect','qa_model'])$(id).add(new Option(m.startsWith('claude-api::')?'Anthropic Claude · '+m.slice(12):m.startsWith('openrouter::')?'OpenRouter · Free':m.startsWith('free-ai::')?'Free.ai · token balance · '+m.slice(9):m.startsWith('gemini-api::')?'Google Gemini · '+m.slice(12):m.startsWith('external:')?'External · '+m.slice(9):m,m))}if(prev){
  for(const [id,value] of Object.entries(prev))$(id).value=value;
  for(const vote of votes())vote.checked=checked.has(vote.value);
 }else if(v.models.includes('qwen3:8b'))$('model').value='qwen3:8b';
 modelsReady=true;applyBudget();if(restorePending)restore(restorePending);else for(const id of Object.keys(roleDefaults))syncThinking(id)}).catch(error);
}
reloadCatalog();
loadWorkspaces().catch(error);refresh();setInterval(refresh,3000)
</script></html>"""
